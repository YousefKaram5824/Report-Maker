# HMIS `reports new version` — Complete Report, Query, Schema & RAG Improvement Analysis

## 1. Executive Summary & Critical RAG Findings

This analysis covers **all 57 JRXML reports** inside `reports new version/` across 5 organizational groups (`outpatient`: 20, `(root)`: 17, `pharmacy`: 9, `patient accounting`: 7, `inpatient management`: 4), cross-referenced against the live Oracle catalog (`studio_data/oracle_catalog.csv`: 3,292 tables / 44,773 columns), `hmis_jrxml_studio/rag/hmis_seed_knowledge.json`, and `hmis_jrxml_studio/rag/report_patterns.json`.

| Metric | Count | Covered in RAG Seed | Gap / Missing |
|---|---:|---:|---:|
| JRXML Reports Analyzed | **57** | 12 blueprints | **~15–18 report archetypes unblueprinted** |
| `HMIS` Oracle Catalog Tables Used | **63** | 49 | **14 missing from seed** |
| Cross-Schema / External Tables (`FMIS` / `INV_*` / `DMS_*` / `ACR_*`) | **18** | 0 | **18 missing from BOTH `oracle_catalog.csv` and seed** |
| `HMIS` Qualified `TABLE.COLUMN` References | **283** | 141 | **142 missing from seed** |
| Cross-Schema `TABLE.COLUMN` References | **89** | 0 | **89 completely invisible to RAG** |
| Unique Table-to-Table SQL Joins | **212** | 76 seed relationships | **~136 production joins not in seed** |

### Top 3 Structural Gaps Discovered

1. **Cross-Schema Blind Spot (`FMIS` / `INV_*` / `DMS_*` / `ACR_*`)**: Nine Pharmacy/Inventory reports query `INV_STP_WAREHOUSE` (8 reports), `DMS_STP_BRANCH` (8), `INV_STP_UNITS` (6), `INV_TRN_TRANSACTION_WAREHOUSE` (6), `INV_STP_ITEM_MASTER` (4), `ACR_STP_CUSTOMER` (2), `INV_TRN_TRANSACTION_DETAIL`, `INV_TRN_TRANSACTION_HEADER`, and `INV_TRN_REQUEST_ORDER_HEADER` (often via `FMIS.` schema prefix or synonyms). Because `rag/oracle_catalog.py` only queries `USER_TAB_COLUMNS` (current user `HMIS`), **none of these tables exist in `oracle_catalog.csv`**, making it impossible for RAG to retrieve them.
2. **14 Missing `HMIS` Tables & 142 Missing `HMIS` Columns in Seed Knowledge**: Production reports rely heavily on `DATE_FORMAT_MASK` (15 reports), `AMFACSTP`, `EVENTS`, `MMARCHIVE`, Operating Room tables (`RTOPRTRN`, `RYOPRPRC`, `RYOPRTYP`), and lookup tables (`TYACOMOD`, `TYADMITT`, `TYAGECOD`, `TYOCUPTN`, `TYTRNHOS`), plus 142 unannotated columns on already-seeded tables (such as `BMAPNBOK`, `AHTRNHST`, `AMPATBIO`, `AMCHARGE`).
3. **Rich Production SQL Patterns Not Yet Captured in RAG**: Across the 57 reports, queries rely on recurring HMIS conventions — `DATE_FORMAT_MASK` for hospital date formatting, `THTYPE <> 'P'` / `THCNLD IS NULL` for valid billing rows, `NVL($P{lang},'L')` bilingual switching, `DECODE`/`CASE` status translations, CTEs (`WITH PARAMS AS (...)`), and multi-hop joins (e.g., `AHTRNHST` → `AMCHARGE` → `TYDEPART`).

## 2. Complete Per-Report Analysis (All 57 Reports)

### 2.1 Outpatient Reports (`outpatient/`, 20 reports)

| # | Report File | Intended Output / Title | Tables Used | Key Filters & Joins | Output Fields / Grouping |
|---:|---|---|---|---|---|
| 1 | `chem_clnc_j.jrxml` | Clinic Appointments Report · تقرير حجوزات العيادات | `AMDOCMST`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMAPNCMT`, `BMPHYSICALRES`, `BMRSCMST` (+1) | `bmapnbok.abmedn =`; `bmapnbok.abnmbr =` | Fields (33): `ABRSCD, ABDRN, ABMEDN, ABFCCD, ABBKDT, ABDATE (+27)` / Groups: `ABRSCDK` |
| 2 | `clinic_book_j.jrxml` | Clinic Booking List · كشف حجز العيادات | `AMDOCMST`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMPHYSICALRES`, `BMRSCMST`, `MMARCHIVE` (+1) | `m.MR =`; `bmapnbok.abmedn =` | Fields (33): `ABRSCD, ABDRN, ABMEDN, ABFCCD, ABDATE, ABBKDT (+27)` / Groups: `ABRSCDK` |
| 3 | `outpat_apnt_res_rep_j.jrxml` | Resources / Appointment Report · تقرير المواعيد / الموارد | `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMMORPRC`, `BMPHYSICALRES`, `BMRSCMST`, `BYAPNSTS` (+6) | `bmapnbok.abptak =`; `bmapnbok.abnmbr =`; `BMAPNBOK.ABSPCD =` | Fields (48): `PBPTNL, PBPTNA, ABDATE, ABNMBR, ABMEDN, ASASNL (+42)` / Groups: `clinic, booking_user` |
| 4 | `outpat_apnt_stat_sum_j.jrxml` | Appointment Status Summary · ملخص حالات الحجوزات | `AHTRNHST`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMMORPRC`, `BMRSCPRC`, `DATE_FORMAT_MASK` (+2) | 0 join(s) | Fields (30): `ABDATE, ABDRN, ABBGTM, TOT_CASH, TOT_CRDT, MALE (+24)` / Groups: `spc, fincat` |
| 5 | `outpat_app_day_j.jrxml` | Appointments for Clinics Per Day · الحجز في العيادات لكل يوم | `AMDOCMST`, `BMAPNBOK`, `BMCLNPRC`, `BMMORPRC`, `BMPHYSICALRES`, `DATE_FORMAT_MASK`, `TYCLINIC`, `TYHSPTAL` | `bmapnbok.abnmbr =`; `bmmorprc.MPCLCD =`; `bmmorprc.mpprcd =` | Fields (33): `ABCLCD, ABDRN, MPRSCD, MPPRCD, MPCHIT, ABBGTM (+27)` / Groups: `abdate, resource, clinic` |
| 6 | `outpat_appn_sts_sum_j.jrxml` | Appointment Status Summary · ملخص حالة المواعيد | `AMDOCMST`, `BMAPNBOK`, `BMMORPRC`, `BMRSCMST`, `BMRSCPRC`, `TYCLINIC`, `TYHSPTAL`, `TYPRCCOD` | `b.abfccd =`; `b.abcasn = 1`; `b.abfccd <>` | Fields (44): `abmedn, abcasn, abdate, abfora, pcpccd, pcpcsp (+38)` / Groups: `DoctorGroup` |
| 7 | `outpat_canc_bills_j.jrxml` | Cancelled Bills / Payment Details · الفواتير الملغاة / تفاصيل الدفع | `AHPAYDTL`, `TYHSPTAL` | 0 join(s) | Fields (10): `pdbiln, pdamnt, pdptyp, pdcrdt, pdusid, pdrcpt (+4)` |
| 8 | `outpat_clnc_lst_det_sts_j.jrxml` | Clinic Appointments Detail · تفاصيل حجوزات العيادات | `AMDOCMST`, `AMFINCAT`, `AMPATACT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMRSCMST`, `DATE_FORMAT_MASK` (+4) | `bmapnbok.abmedn =`; `ampatbio.pbsxcd =`; `bmapnbok.ABACTN =` | Fields (47): `ABNMBR, ABBKDT, ABUSID, ABPTAK, PBOLDM, PBMEDN (+41)` / Groups: `spcdoctr` |
| 9 | `outpat_daily_apnt_j.jrxml` | Daily Appointments · الحجوزات اليومية | `AMDOCMST`, `BMAPNBOK`, `BMCLNPRC`, `BMMORPRC`, `BMPHYSICALRES`, `BMRSCMST`, `DATE_FORMAT_MASK`, `TYCLINIC` (+1) | `bmapnbok.abnmbr =`; `bmmorprc.mprscd =`; `bmmorprc.mpprcd =` | Fields (33): `ABCLCD, ABDRN, MPRSCD, MPPRCD, MPCHIT, CPFLUP (+27)` / Groups: `g1_abclcd, doctr, abdate` |
| 10 | `outpat_dly_stat_clnc_j.jrxml` | Daily Statistics per Clinic / Consultant · الإحصائيات اليومية حسب العيادة / الاستشاري | `AMDOCMST`, `BMAPNBOK`, `BMCLNPRC`, `BMMORPRC`, `BMPHYSICALRES`, `TYCLINIC`, `TYHSPTAL` | `cp.cpflup='N'`; `cp.cpflup='Y'`; `cp.cpflup IS NULL` | Fields (18): `abhscd, hshsnl, hshsna, abclcd, abrscd, resource_desc (+12)` / Groups: `ResourceGroup, ClinicGroup` |
| 11 | `outpat_doctr_appnt_j.jrxml` | Doctor Appointments · حجوزات الأطباء | `AMDOCMST`, `BMAPNBOK`, `BMMORPRC`, `BMPHYSICALRES`, `BMRSCMST`, `BMRSCPRC`, `DATE_FORMAT_MASK`, `TYCLINIC` (+1) | `bmapnbok.abrscd =` | Fields (28): `ABCLCD, ABDRN, MPRSCD, MPPRCD, MPCHIT, RPFLUP (+22)` / Groups: `clinic, doctr` |
| 12 | `outpat_fut_appn_j.jrxml` | Future Appointments · المواعيد المستقبلية | `AMDOCMST`, `BMAPNBOK`, `BMPHYSICALRES`, `TYCLINIC`, `TYHSPTAL` | `CTE`; `b.abdrn=`; `b.abclcd=` | Fields (13): `abclcd, abrscd, abdrn, abdate, clclnl, clclna (+7)` / Groups: `ClinicGroup, ResourceGroup` |
| 13 | `outpat_inpat_bio_j.jrxml` | Patients Information · بيانات المرضى | `AMPATBIO` | 0 join(s) | Fields (15): `PBPTNL, PAADDT, PBPTNA, PBPTTL, PBPTAD, HSHSNL (+9)` |
| 14 | `outpat_prc_lst_j.jrxml` | Price List · قائمة الأسعار | `AMCHARGE`, `AMFACSTP`, `DATE_FORMAT_MASK`, `TYDEPART`, `TYHSPTAL` | `amcharge.chdpcd =` | Fields (20): `CHDPCD, DPDPNL, DPDPNA, CHCHIT, CHITNL, CHITNA (+14)` / Groups: `DEPT_CD` |
| 15 | `outpat_ref_appn_sts_j.jrxml` | Referral Appointment Status · حالة حجوزات التحويل | `AMFINCAT`, `AMPATBIO`, `BMAPNBOK`, `BMAPNCMT`, `BMMORPRC`, `BMRSCMST`, `TYCLINIC`, `TYHSPTAL` (+2) | `c1.clclcd =`; `c2.clclcd =`; `P.PBMEDN =` | Fields (27): `PBPTNL, PBPTNA, PATIENT_AGE, ABDATE, ABNMBR, BMAPNBOK_ABMEDN (+21)` / Groups: `ClinicGroup` |
| 16 | `outpat_revnu_j.jrxml` | Patient Revenue Report · تقرير إيرادات المرضى | `AHTRNHST`, `TYHSPTAL`, `ACR_STP_CUSTOMER`, `DMS_STP_BRANCH` | `CTE`; `T.THIOP=`; `T.THIOP='I'`; `T.THTYPE IN ('C','R')` | Fields (15): `REPORT_YEAR, COMPANY_COUNT, COMPANY_REVENUE, CASH_COUNT, CASH_REVENUE, SYNDICATE_COUNT (+9)` |
| 17 | `outpat_sum_clnc_stat_j.jrxml` | Clinics Statistics Summary · ملخص إحصائيات العيادات | `AMDOCMST`, `BMAPNBOK`, `BMDLYSCD`, `BMMORPRC`, `BMPHYSICALRES`, `BMPLNTMP`, `BMRSCMST`, `BMRSCPRC` (+2) | `CTE`; `rp.rpflup = 'Y'`; `b.abcasn = 2`; `b.abptak IN ('N','B')` | Fields (21): `REPORT_DATE, ABHSCD, ABCLCD, ABRSCD, ABDRN, CLINIC_NAME (+15)` / Groups: `DateGroup, ClinicGroup` |
| 18 | `outpat_tot_chg_clnc_dtl_j.jrxml` | Total Charges by Clinic - Details · إجمالي الرسوم حسب العيادة - تفصيلي | `AHTRNHST`, `AMCHARGE`, `AMFINCAT`, `AMPATBIO`, `BMPHYSICALRES`, `TYCLINIC`, `TYDEPART`, `TYHSPTAL` | `c1.clclcd =`; `c2.clclcd =`; `p.prrscd =` | Fields (31): `AHTRNHST_THTYPE, AHTRNHST_THMEDN, AHTRNHST_THACTN, AHTRNHST_THIOP, AHTRNHST_THCHIT, AMCHARGE_CHITNL (+25)` / Groups: |
| 19 | `outpat_tot_chg_clnc_sum_j.jrxml` | Total Charges for Resource - Summary · إجمالي الرسوم للمورد - ملخص | `AHTRNHST`, `AMCHARGE`, `AMFINCAT`, `AMPATBIO`, `BMPHYSICALRES`, `TYDEPART`, `TYHSPTAL` | `TYDEPART.DPDPCD =`; `AMPATBIO.PBMEDN =`; `AMCHARGE.CHCHIT =` | Fields (28): `AHTRNHST_THTYPE, AHTRNHST_THMEDN, AHTRNHST_THACTN, AHTRNHST_THIOP, AHTRNHST_THCHIT, AMCHARGE_CHITNL (+22)` / Groups: |
| 20 | `outpat_wk_act_doc_pat_j.jrxml` | Booking List Report · تقرير قائمة الحجوزات | `AMDOCMST`, `AMPATBIO`, `BMAPNBOK`, `BMPHYSICALRES`, `TYCLINIC`, `TYHSPTAL` | `p1.prrscd =`; `p2.prrscd =`; `c1.clclcd =` | Fields (20): `hospital_name_en, hospital_name_ar, abactn, abmedn, abdate, abclcd (+14)` / Groups: `ResourceGroup, ClinicGroup, Doc |

### 2.2 Pharmacy & Inventory Reports (`pharmacy/`, 9 reports)

| # | Report File | Intended Output / Title | Tables Used | Key Filters & Joins | Output Fields / Grouping |
|---:|---|---|---|---|---|
| 1 | `PCY_ADDITION_PHARMACY.jrxml` | Pharmacy Transactions · حركات الصيدلية | `AMCHARGE`, `AMPATBIO`, `PHTRNHST`, `PMDRGCST`, `PMDRGMST`, `PMPMCSTK`, `PMSPLMST`, `PMTRNTYP` (+6) | `U.USUSID =`; `IM.ITEM_ID =`; `W2.WAREHOUSE_ID =` | Fields (28): `PTTRNN, PATIENT_TYPE, HSHSNL, HSHSNA, SPSPNL, PHARMACY_CODE (+22)` / Groups: `usr, phc` |
| 2 | `pcy_char_disp.jrxml` | Total Dispense For Charge Item · إجمالي المصروف من صنف معين | `AHTRNHST`, `AMNRSSTN`, `PHTRNHST`, `PMDRGMST`, `TYHSPTAL`, `TYUSRPRF` | `A.THNSCD =`; `D.DUDRCD =`; `P.PTMEDN =` | Fields (10): `DRUG_CODE, DRUG_NAME, THNSCD, PTUSIP, USER_NAME, TOTAL_QTY (+4)` / Groups: `NURSE_STATION` |
| 3 | `pcy_drg_loc_j.jrxml` | Pharmacy Inventory Sheet · تقرير مخازن الصيدلية | `AMCHARGE`, `PMDRGMST`, `PYDSGFRM`, `TYHSPTAL`, `DMS_STP_BRANCH`, `INV_STP_ITEM_MASTER`, `INV_STP_UNITS`, `INV_STP_WAREHOUSE` (+1) | `CTE`; `DRG.DUIVUT = 'D'`; `WH.BRANCH_ID =`; `WH.WAREHOUSE_ID =` | Fields (27): `PSPHCD, PSDRCD, PSBTN, PSEXDT, PSCUCT, DUBRNM (+21)` / Groups: `pharmacy, drug` |
| 4 | `pcy_drg_trnsf_dptk_j.jrxml` | Drug Transfer Report · تقرير نقل الدواء | `DATE_FORMAT_MASK`, `PMDRGMST`, `TYHSPTAL`, `DMS_STP_BRANCH`, `INV_STP_ITEM_MASTER`, `INV_STP_WAREHOUSE`, `INV_TRN_REQUEST_ORDER_HEADER`, `INV_TRN_TRANSACTION_HEADER` (+4) | `CTE`; `B.BRANCH_ID =`; `D.BRANCH_ID =`; `D.WAREHOUSE_ID =` | Fields (33): `BRANCH_CODE, PTPHCD, PTDRCD, PTQTY, PTBTN, PTPHC2 (+27)` / Groups: `frm, to, drg` |
| 5 | `pcy_dsp_drg_j.jrxml` | Dispensed Drugs to Warehouse · صرف الأدوية إلى المستودعات | `AMCHARGE`, `DATE_FORMAT_MASK`, `PHTRNHST`, `PMDRGMST`, `TYHSPTAL`, `TYUSRPRF`, `DMS_STP_BRANCH`, `INV_STP_UNITS` (+1) | `DFM.ACT = 'Y'` | Fields (44): `PTTRNN, PTTYPE, PTPHCD, PTDRCD, PTQTY, PTUNIT (+38)` / Groups: `pthphc2` |
| 6 | `pcy_dubarc_j.jrxml` | crdflr_j | `AMPATBIO`, `OTOCURNC`, `OTORDERS`, `PMDRGMST`, `PYADMROT` | `otocurnc.ocordn =` | Fields (23): `ORORDN, ORMEDN, ORACTN, ORNSCD, ORRMCD, ORBDCD (+17)` / Groups: `mednactn, ORDERK` |
| 7 | `pcy_expry_drg_j.jrxml` | Expired Drug Stock Inquiry · الأدوية المنتهية الصلاحية | `AMCHARGE`, `DATE_FORMAT_MASK`, `PMDRGMST`, `TYHSPTAL`, `DMS_STP_BRANCH`, `INV_STP_UNITS`, `INV_STP_WAREHOUSE`, `INV_TRN_TRANSACTION_WAREHOUSE` | `CTE`; `ITW.LOT_EXPIRATION_DATE IS NULL`; `DFM.ACT = 'Y'`; `S.QUANTITY_ON_HAND > 0` | Fields (22): `WAREHOUSE_ID, LOT_CONTROL_NUMBER, LOT_EXPIRATION_DATE, QUANTITY_ON_HAND, MAIN_ITEM_UNIT_ID, ITEM_ID (+16)` / Groups: |
| 8 | `pcy_near_expr_j.jrxml` | Expired Drug Stock Inquiry 2 · الأدوية المنتهية الصلاحية 2 | `AMCHARGE`, `DATE_FORMAT_MASK`, `PMDRGMST`, `TYHSPTAL`, `DMS_STP_BRANCH`, `INV_STP_ITEM_MASTER`, `INV_STP_UNITS`, `INV_STP_WAREHOUSE` (+1) | `CTE`; `S.LOT_EXPIRATION_DATE IS NULL`; `D.DUBRNM IS NOT NULL`; `DFM.ACT = 'Y'` | Fields (23): `PSPHCD, PSBTN, PSEXDT, PSHNQY, PSCUPR, PSUNIT (+17)` / Groups: `pcdexp` |
| 9 | `pcy_ret_drug_j.jrxml` | Returned Drugs · الأدوية المرتجعة | `AMCHARGE`, `AMPATBIO`, `DATE_FORMAT_MASK`, `PHTRNHST`, `PMDRGMST`, `TYHSPTAL`, `DMS_STP_BRANCH`, `INV_STP_UNITS` (+2) | `S.LOT_EXPIRATION_DATE IS NULL`; `S.ACTUAL_COST IS NOT NULL`; `DFM.ACT = 'Y'` | Fields (28): `PTPHCD, PTDRCD, PTBTN, PTMEDN, PTPHC2, PTTRNN (+22)` / Groups: `medgrp` |

### 2.3 Patient Accounting Reports (`patient accounting/`, 7 reports)

| # | Report File | Intended Output / Title | Tables Used | Key Filters & Joins | Output Fields / Grouping |
|---:|---|---|---|---|---|
| 1 | `fin_crdt_lst_nat_j.jrxml` | Credit List Report - HMIS · تقرير قائمة الائتمان - نظام إدارة المستشفيات | `AHTRNHST`, `AMCHARGE`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `TYHSPTAL`, `TYNATION`, `TYUSRPRF` | `F.FCFCCD =`; `F.FCIOFG =`; `PE.PBMEDN =` | Fields (37): `THHSCD, THMEDN, THFCCD, THTTAM, THPTAM, THCRTM (+31)` |
| 2 | `fin_doc_inc_srv_j.jrxml` | Doctor Income Service Report · تقرير دخل الأطباء بالخدمة | `AHTRNHST`, `AMCHARGE`, `AMDOCMST`, `AMFINCAT`, `AMPATBIO`, `INSURANCE_COMPANY_VIEW`, `TYHSPTAL`, `TYUSRPRF` | `V.CODE =`; `V.HOSPITAL_CODE =`; `AHTRNHST.THCHIT =` | Fields (33): `DMDRNL, DMDRNA, HSHSNL, HSHSNA, THDATE, THMEDN (+27)` / Groups: `DoctorGroup` |
| 3 | `fin_doc_inc_sts_j.jrxml` | Doctor Income Analysis Report - HMIS · تقرير تحليل دخل الأطباء - نظام إدارة المستشفيات | `AHTRNHST`, `AMDOCMST`, `AMFINCAT`, `TYHSPTAL`, `TYUSRPRF` | `A.THFCCD =`; `A.THDRN =`; `A.THUSIP =` | Fields (15): `THPTAM, THHSLT, THTTPR, THIOP, FCFCCD, FCFCNL (+9)` / Groups: `DoctorGroup` |
| 4 | `fin_pat_wthout_fb_j.jrxml` | Patients Without Final Bill · المرضى بدون فاتورة نهائية | `AHTRNHST`, `AMFINCAT`, `AMPATACT`, `AMPATBIO`, `INSURANCE_COMPANY_VIEW`, `TYHSPTAL`, `TYUSRPRF` | `v.code =`; `v.hospital_code =`; `ampatact.pamedn =` | Fields (23): `thfccd, fcfcnl, fcfcna, thiop, pamedn, paactn (+17)` / Groups: `InsGroup, FinCatGroup, AccGroup` |
| 5 | `fin_rev_dep_j.jrxml` | Patient Revenue By Department (Summary) · إيرادات المرضى حسب القسم (ملخص) | `AMCHARGE`, `TYDEPART`, `TYHSPTAL`, `TYUSRPRF` | `AHTRNHST.THCHIT =`; `AMCHARGE.CHGLCS =`; `AHTRNHST.THUSIP =` | Fields (12): `CHGLCS, PCNAMA, PCNAML, THTTAM, THPTAM, THHSLT (+6)` / Groups: `CostCenterGroup` |
| 6 | `fin_tmp_srv_j.jrxml` | Temporary Account Services · خدمات الحساب المؤقت | `AMCHARGE`, `AMDOCMST`, `AMFINCAT`, `AMPATBIO`, `INSURANCE_COMPANY_VIEW`, `TYHSPTAL`, `TYMEDSRV`, `TYSERCOD` (+1) | `AHTRNHST.THMEDN =`; `AHTRNHST.THCHIT =`; `AHTRNHST.THFCCD =` | Fields (44): `THDATE, THMEDN, THACTN, THIOP, THCHIT, THSRCD (+38)` / Groups: `RegionGroup, InsuranceGroup` |
| 7 | `reset_depositep_j.jrxml` | Deposit Payment — Receipt / Deposit Payment — Voucher / (Re-Print) · إيداع أمانة — إيصال / إيداع أمانة — أذن د | `AHTRNHST`, `AMCHARGE`, `AMFINCAT`, `AMPATBIO`, `TYHSPTAL`, `TYSEXCOD` | 0 join(s) | Fields (41): `THMEDN, PBPTNL, PBPTNA, SXSXNL, SXSXNA, CHITNA (+35)` / Groups: `drn` |

### 2.4 Inpatient Management Reports (`inpatient management/`, 4 reports)

| # | Report File | Intended Output / Title | Tables Used | Key Filters & Joins | Output Fields / Grouping |
|---:|---|---|---|---|---|
| 1 | `ADM_FRM_j.jrxml` | Admission Form · استمارة دخول | `AJDADMIT`, `AMCASDTA`, `AMDOCMST`, `AMFINCAT`, `AMNRSSTN`, `AMPATACT`, `AMPATBIO`, `AMPATBIO_EXTEN` (+20) | `ampatbio_exten.pbidtp =`; `ampatbio_exten.pbntcd =`; `ajdadmit.daaccd =` | Fields (118): `PBMEDN, PBMOBILE, CSDRN, PBIDNO, PBPTNL, PBPTNA (+112)` |
| 2 | `Bed_Occupancy_Grouped.jrxml` | Inpatient Census Statement · بيان بعدد المرضى المقيمين | `AJDADMIT`, `AMCASDTA`, `AMNRSSTN`, `AMPATACT`, `AMRABMST`, `TYHSPTAL` | `CTE`; `UNION`; `c.csiofg='I'`; `c.csmedn>0`; `c.cscasn IS NOT NULL` | Fields (13): `GROUP_ORDER, STATION_CODE, DEPARTMENT_NAME, TOTAL_BEDS, TOTAL_CASES, OCCUPIED_BEDS (+7)` / Groups: `DepartmentGroup` |
| 3 | `Monthly_Bed_Occupancy.jrxml` | Monthly Bed Occupancy · الإشغال الشهري للأسرّة | `AJDADMIT`, `AMNRSSTN`, `AMRABMST`, `EVENTS`, `TYHSPTAL` | `CTE`; `UNION`; `n.NSNSCD=`; `d.DAACTN>0`; `d.DAMEDN>0` | Fields (24): `UNKNOWN_DAYS, MONTH_DATE, MONTH_NAME, S1_NAME, S1_DAYS, S1_CAP (+18)` |
| 4 | `disfrm_j.jrxml` | Discharge Form · نموذج خروج | `AMCASDTA`, `AMDOCMST`, `AMFINCAT`, `AMPATACT`, `AMPATBIO`, `MJBAKBON`, `TYDGNCOD`, `TYDSCHRG` (+1) | `amcasdta.csdrn =`; `amcasdta.csdhcd =`; `amcasdta.csmedn =` | Fields (33): `PBPTNL, PBPTNA, DHDHNL, DHDHNA, DMDRNL, DMDRNA (+27)` |

### 2.5 Root / Cross-Domain Reports (`(root)`, 17 reports)

| # | Report File | Intended Output / Title | Tables Used | Key Filters & Joins | Output Fields / Grouping |
|---:|---|---|---|---|---|
| 1 | `Bed_Occupancy_Grouped.jrxml` | Inpatient Census Statement · بيان بعدد المرضى المقيمين | `AJDADMIT`, `AMCASDTA`, `AMNRSSTN`, `AMPATACT`, `AMRABMST`, `TYHSPTAL` | `CTE`; `UNION`; `c.csiofg='I'`; `c.csmedn>0`; `c.cscasn IS NOT NULL` | Fields (13): `GROUP_ORDER, STATION_CODE, DEPARTMENT_NAME, TOTAL_BEDS, TOTAL_CASES, OCCUPIED_BEDS (+7)` / Groups: `DepartmentGroup` |
| 2 | `Monthly_Bed_Occupancy.jrxml` | Monthly Bed Occupancy · الإشغال الشهري للأسرّة | `AJDADMIT`, `AMNRSSTN`, `AMRABMST`, `EVENTS`, `TYHSPTAL` | `CTE`; `UNION`; `n.NSNSCD=`; `d.DAACTN>0`; `d.DAMEDN>0` | Fields (24): `UNKNOWN_DAYS, MONTH_DATE, MONTH_NAME, S1_NAME, S1_DAYS, S1_CAP (+18)` |
| 3 | `Monthly_Pharmacy_Sales.jrxml` | Monthly Pharmacy Sales Report · تقرير المبيعات الشهرية للصيدلية | `AHTRNHST`, `AMFINCAT`, `PHTRNHST`, `INV_STP_WAREHOUSE`, `INV_TRN_TRANSACTION_DETAIL` | `CTE`; `W.WAREHOUSE_ID =`; `W.BRANCH_ID = 1`; `W.PHARMACY_CODE IS NOT NULL` | Fields (19): `PHARMACY_CODE, MONTH_LABEL, TOTAL_SALES, COST, PROFIT, DISCOUNT (+13)` |
| 4 | `chem_clnc_j.jrxml` | Chemical Clinics List · كشف غرف الكيماوى | `AMDOCMST`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMAPNCMT`, `BMPHYSICALRES`, `BMRSCMST` (+1) | `bmapnbok.abmedn =`; `bmapnbok.abnmbr =` | Fields (33): `ABRSCD, ABDRN, ABMEDN, ABFCCD, ABBKDT, ABDATE (+27)` / Groups: `ABRSCDK` |
| 5 | `clinic_book_j.jrxml` | كشف حجز العيادات · Clinic List | `AMDOCMST`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMPHYSICALRES`, `BMRSCMST`, `MMARCHIVE` (+1) | `m.MR =`; `bmapnbok.abmedn =` | Fields (33): `ABRSCD, ABDRN, ABMEDN, ABFCCD, ABDATE, ABBKDT (+27)` / Groups: `ABRSCDK` |
| 6 | `disfrm_j.jrxml` | Discharge Form · نموذج خروج | `AMCASDTA`, `AMDOCMST`, `AMFINCAT`, `AMPATACT`, `AMPATBIO`, `MJBAKBON`, `TYDGNCOD`, `TYDSCHRG` (+1) | `amcasdta.csdrn =`; `amcasdta.csdhcd =`; `amcasdta.csmedn =` | Fields (33): `PBPTNL, PBPTNA, DHDHNL, DHDHNA, DMDRNL, DMDRNA (+27)` |
| 7 | `fin_crdt_lst_nat_j.jrxml` | Credit List Report - HMIS · تقرير قائمة الائتمان - نظام إدارة المستشفيات | `AHTRNHST`, `AMCHARGE`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `TYHSPTAL`, `TYNATION`, `TYUSRPRF` | `PE.PBMEDN =`; `F.FCFCCD =`; `F.FCIOFG =` | Fields (40): `THHSCD, THMEDN, THFCCD, THTTAM, THPTAM, THCRTM (+34)` |
| 8 | `hmis_rag_report_j.jrxml` | I need a daily report for patients and doctors · I need a daily report for patients and doctors | `HMIS_DEPT`, `HMIS_DOCTORS`, `HMIS_HOSP`, `HMIS_INSURANCE`, `HMIS_PATIENTS`, `HMIS_VISITS` | `D.DPCD =`; `DOC.DRCD =`; `P.PAT_ID =` | Fields (14): `DOCTOR, MMOHGDATE, AGEFROMUNIT, AGETOUNIT, DOCTOR_CHART_OF_ACCOUNT_ID, DOCTOR_COST_CENTER_ID (+8)` / Groups: `DOCTOR |
| 9 | `outpat_appn_sts_sum_j.jrxml` | Appointment Status Summary · ملخص حالة المواعيد | `AMDOCMST`, `BMAPNBOK`, `BMMORPRC`, `BMRSCMST`, `BMRSCPRC`, `TYCLINIC`, `TYHSPTAL`, `TYPRCCOD` | `b.abfccd =`; `b.abcasn = 1`; `b.abfccd <>` | Fields (44): `abmedn, abcasn, abdate, abfora, pcpccd, pcpcsp (+38)` / Groups: `DoctorGroup` |
| 10 | `outpat_inpat_bio_j.jrxml` | Patients Information · بيانات المرضى | `AMPATBIO` | 0 join(s) | Fields (15): `PBPTNL, PAADDT, PBPTNA, PBPTTL, PBPTAD, HSHSNL (+9)` |
| 11 | `outpat_prc_lst_j.jrxml` | Price List · قائمة الأسعار | `AMCHARGE`, `AMFACSTP`, `DATE_FORMAT_MASK`, `TYDEPART`, `TYHSPTAL` | `amcharge.chdpcd =` | Fields (20): `CHDPCD, DPDPNL, DPDPNA, CHCHIT, CHITNL, CHITNA (+14)` / Groups: `DEPT_CD` |
| 12 | `outpat_ptrack_j.jrxml` | Out-Patient Services List · قائمة خدمات المريض الخارجي | `TYHSPTAL` | 0 join(s) | Fields (29): `AHTRNHST_THHSCD, AHTRNHST_THACTN, AHTRNHST_THMEDN, AMPATBIO_PBMEDN, AMPATBIO_PBPTNL, AMPATBIO_PBPTNA (+23)` / Groups |
| 13 | `outpat_revnu_j.jrxml` | Patient Revenue Report · تقرير إيرادات المرضى | `AHTRNHST`, `TYHSPTAL`, `ACR_STP_CUSTOMER`, `DMS_STP_BRANCH` | `CTE`; `T.THIOP=`; `T.THIOP='I'`; `T.THTYPE IN ('C','R')` | Fields (15): `REPORT_YEAR, COMPANY_COUNT, COMPANY_REVENUE, CASH_COUNT, CASH_REVENUE, SYNDICATE_COUNT (+9)` |
| 14 | `outpat_revnu_o_j.jrxml` | Outpatient Revenue · إيرادات المرضى الخارجيين | `AHTRNHST`, `AMDOCMST`, `AMFINCAT`, `AMPATACT`, `AMPATBIO`, `DATE_FORMAT_MASK`, `TYDEPART`, `TYHSPTAL` | 0 join(s) | Fields (39): `THHSCD, THACTN, THMEDN, THFCCD, THTTAM, THPTAM (+33)` / Groups: `fccd, dpt, biln` |
| 15 | `regest_j.jrxml` | Patient Booking Slip · إيصال حجز المريض | `AMCHARGE`, `AMDOCMST`, `AMFINCAT`, `AMPATBIO`, `AMPATBIO_EXTEN`, `BMAPNBOK`, `BMMORPRC`, `TYHSPTAL` (+2) | `CTE` | Fields (29): `ABNMBR, ABMEDN, ABACTN, ABFCCD, PBPTNL, PBPTNA (+23)` / Groups: `booking_group` |
| 16 | `reset_depositep_j.jrxml` | Re-Print · إعادة طباعة | `AHTRNHST`, `AMCHARGE`, `AMFINCAT`, `AMPATBIO`, `TYHSPTAL`, `TYSEXCOD` | 0 join(s) | Fields (41): `THMEDN, PBPTNL, PBPTNA, SXSXNL, SXSXNA, CHITNA (+35)` / Groups: `drn` |
| 17 | `reset_depositep_j_ge.jrxml` | Deposit Payment — Receipt / Deposit Payment — Voucher / (Re-Print) · إيداع أمانة — إيصال / إيداع أمانة — أذن د | `AHTRNHST`, `AMCHARGE`, `AMFINCAT`, `AMPATBIO`, `TYHSPTAL`, `TYSEXCOD` | 0 join(s) | Fields (41): `THMEDN, PBPTNL, PBPTNA, SXSXNL, SXSXNA, CHITNA (+35)` / Groups: `drn` |

## 3. Complete Table Inventory & Domain Classification

Every real table/view referenced across the 57 reports (excluding CTE aliases), showing its primary domain, report frequency, catalog presence, and RAG seed status.

| Table | Reports | Primary Domain | In `oracle_catalog.csv` | In RAG Seed | Purpose / Notes |
|---|---:|---|---|---|---|
| `TYHSPTAL` | 52 | `outpatient` | Yes | Yes | Hospitals/facilities master table with English and Arabic names |
| `AMPATBIO` | 29 | `patient_accounting` | Yes | Yes | Patient biography master table (medical number, English and Arabic names) |
| `AMFINCAT` | 25 | `patient_accounting` | Yes | Yes | Financial categories master table (cash, credit, insurance, inpatient/outpatient) |
| `AMDOCMST` | 22 | `outpatient` | Yes | Yes | Doctors master table with English and Arabic names and active status |
| `AMCHARGE` | 19 | `patient_accounting` | Yes | Yes | Charge items and medical services catalog linked to cost centers/departments |
| `BMAPNBOK` | 18 | `outpatient` | Yes | Yes | Core outpatient appointments booking table (clinic, doctor, resource, patient, date, status, re |
| `AHTRNHST` | 16 | `patient_accounting` | Yes | Yes | Core patient accounting transaction history fact table (charges, revenue, discounts, patient/co |
| `DATE_FORMAT_MASK` | 15 | `outpatient` | Yes | **MISSING** | Hospital date-format configuration lookup |
| `BMPHYSICALRES` | 14 | `outpatient` | Yes | Yes | Physical clinic resources / rooms lookup table |
| `TYCLINIC` | 13 | `outpatient` | Yes | Yes | Outpatient clinics master table with English and Arabic names |
| `BMRSCMST` | 12 | `outpatient` | Yes | Yes | Appointment resources master table (doctors, rooms, equipment) |
| `TYUSRPRF` | 12 | `patient_accounting` | Yes | Yes | System user profiles table with English and Arabic display names |
| `AMPATBIO_EXTEN` | 11 | `outpatient` | Yes | Yes | Extended patient profile including nationality code |
| `BMMORPRC` | 11 | `outpatient` | Yes | Yes | Additional procedures booked on outpatient appointments |
| `PMDRGMST` | 9 | `pharmacy_inventory` | Yes | Yes | Core HMIS drug/medication master table (code, names, route, dosage, barcode, hospital) |
| `AMPATACT` | 8 | `inpatient` | Yes | Yes | Patient accounts, admissions, discharges, and final bill status |
| `INV_STP_WAREHOUSE` | 8 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | Inventory setup / master table (FMIS/INV schema) |
| `DMS_STP_BRANCH` | 8 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | DMS branch / organization setup table |
| `AMNRSSTN` | 6 | `inpatient` | Yes | Yes | Nursing stations / wards master table with English and Arabic names |
| `TYDEPART` | 6 | `patient_accounting` | Yes | Yes | Hospital departments master table with English and Arabic names |
| `INV_STP_UNITS` | 6 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | Inventory setup / master table (FMIS/INV schema) |
| `INV_TRN_TRANSACTION_WAREHOUSE` | 6 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | Inventory transaction table (FMIS/INV schema) |
| `AJDADMIT` | 5 | `inpatient` | Yes | Yes | Inpatient bed movement, transfer, admission, discharge, and occupancy history |
| `AMCASDTA` | 5 | `inpatient` | Yes | Yes | Inpatient admission cases master (medical no, case no, doctor, admission/discharge date & time, |
| `TYSEXCOD` | 5 | `patient_accounting` | Yes | Yes | Gender/sex lookup table with English and Arabic names |
| `PHTRNHST` | 5 | `pharmacy_inventory` | Yes | Yes | Pharmacy transaction history (dispensed drugs, returns, patient/charge linkage) |
| `BMRSCPRC` | 5 | `outpatient` | Yes | Yes | Resource-to-procedure mapping and pricing table |
| `TYPRCCOD` | 5 | `outpatient` | Yes | Yes | Outpatient procedure codes lookup table |
| `AMRABMST` | 4 | `inpatient` | Yes | Yes | Hospital rooms and beds master table linked to nursing stations |
| `INV_STP_ITEM_MASTER` | 4 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | Inventory setup / master table (FMIS/INV schema) |
| `BMAPNCMT` | 3 | `outpatient` | Yes | Yes | Outpatient appointment comments / notes table |
| `MJBAKBON` | 3 | `inpatient` | Yes | Yes | Case clinical backbone linking admissions to diagnoses (BASDG) and procedures (BASPD) |
| `TYDGNCOD` | 3 | `inpatient` | Yes | Yes | Diagnosis codes (ICD) lookup table with English and Arabic descriptions |
| `TYNATION` | 3 | `patient_accounting` | Yes | Yes | Nationalities lookup table with English and Arabic names |
| `BMCLNPRC` | 3 | `outpatient` | Yes | Yes | Clinic-to-procedure mapping and pricing table |
| `TYREFRAL` | 3 | `outpatient` | Yes | Yes | Appointment referral sources lookup table |
| `INSURANCE_COMPANY_VIEW` | 3 | `patient_accounting` | Yes | Yes | Insurance companies view with code, hospital code, English and Arabic names |
| `MMARCHIVE` | 2 | `outpatient_or` | Yes | **MISSING** | outpatient_or domain table |
| `TYDSCHRG` | 2 | `patient_accounting` | Yes | Yes | Discharge status / type lookup table with English and Arabic names |
| `TYMEDSRV` | 2 | `inpatient` | Yes | Yes | Medical services master table with English and Arabic names |
| `EVENTS` | 2 | `inpatient` | Yes | **MISSING** | inpatient domain table |
| `AMFACSTP` | 2 | `patient_accounting` | Yes | **MISSING** | HMIS master/accounting table (AM* HMIS prefix) |
| `ACR_STP_CUSTOMER` | 2 | `patient_accounting` | **No (cross-schema/view)** | **MISSING** | Accounts Receivable customer setup table |
| `TYDOCSPC` | 2 | `outpatient` | Yes | Yes | Doctor specialties lookup table with English and Arabic names |
| `HMIS_DEPT` | 1 | `general_hmis` | **No (cross-schema/view)** | **MISSING** | Sample/demo view or table |
| `HMIS_DOCTORS` | 1 | `general_hmis` | **No (cross-schema/view)** | **MISSING** | Sample/demo view or table |
| `HMIS_HOSP` | 1 | `general_hmis` | **No (cross-schema/view)** | **MISSING** | Sample/demo view or table |
| `HMIS_INSURANCE` | 1 | `general_hmis` | **No (cross-schema/view)** | **MISSING** | Sample/demo view or table |
| `HMIS_PATIENTS` | 1 | `general_hmis` | **No (cross-schema/view)** | **MISSING** | Sample/demo view or table |
| `HMIS_VISITS` | 1 | `general_hmis` | **No (cross-schema/view)** | **MISSING** | Sample/demo view or table |
| `AMRABCNS` | 1 | `inpatient` | Yes | **MISSING** | HMIS master/accounting table (AM* HMIS prefix) |
| `RTOPRTRN` | 1 | `inpatient` | Yes | **MISSING** | Operating Room / Surgical procedure table |
| `RYOPRPRC` | 1 | `inpatient` | Yes | **MISSING** | Operating Room / Surgical procedure table |
| `RYOPRTYP` | 1 | `inpatient` | Yes | **MISSING** | Operating Room / Surgical procedure table |
| `TYACOMOD` | 1 | `inpatient` | Yes | **MISSING** | Core HMIS lookup/reference code table (TY* HMIS prefix) |
| `TYADMITT` | 1 | `inpatient` | Yes | **MISSING** | Core HMIS lookup/reference code table (TY* HMIS prefix) |
| `TYAGECOD` | 1 | `inpatient` | Yes | **MISSING** | Core HMIS lookup/reference code table (TY* HMIS prefix) |
| `TYIDNTYP` | 1 | `inpatient` | Yes | Yes | Identity document types lookup with English and Arabic descriptions |
| `TYMARTAL` | 1 | `inpatient` | Yes | Yes | Marital status lookup table with English and Arabic names |
| `TYOCUPTN` | 1 | `inpatient` | Yes | **MISSING** | Core HMIS lookup/reference code table (TY* HMIS prefix) |
| `TYRELIGN` | 1 | `inpatient` | Yes | Yes | Religions lookup table with English and Arabic names |
| `TYTRNHOS` | 1 | `inpatient` | Yes | **MISSING** | Core HMIS lookup/reference code table (TY* HMIS prefix) |
| `INV_TRN_TRANSACTION_DETAIL` | 1 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | Inventory transaction table (FMIS/INV schema) |
| `BYAPNSTS` | 1 | `outpatient` | Yes | Yes | Appointment status lookup table |
| `AHPAYDTL` | 1 | `outpatient` | Yes | Yes | Patient payment details history table |
| `BMDLYSCD` | 1 | `outpatient` | Yes | Yes | Daily clinic/resource appointment schedule table |
| `BMPLNTMP` | 1 | `outpatient` | Yes | **MISSING** | Outpatient booking/scheduling table (BM*/BY* HMIS prefix) |
| `TYSERCOD` | 1 | `patient_accounting` | Yes | Yes | Service codes master table with English and Arabic names |
| `PMDRGCST` | 1 | `pharmacy_inventory` | Yes | Yes | Drug cost master table |
| `PMPMCSTK` | 1 | `pharmacy_inventory` | Yes | Yes | Pharmacy stock balance table |
| `PMSPLMST` | 1 | `pharmacy_inventory` | Yes | Yes | Pharmacy suppliers master table |
| `PMTRNTYP` | 1 | `pharmacy_inventory` | Yes | Yes | Pharmacy transaction types lookup table |
| `PYDSGFRM` | 1 | `pharmacy_inventory` | Yes | Yes | Drug dosage forms lookup table (tablet, syrup, vial, etc.) |
| `INV_TRN_REQUEST_ORDER_HEADER` | 1 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | Inventory transaction table (FMIS/INV schema) |
| `INV_TRN_TRANSACTION_HEADER` | 1 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | Inventory transaction table (FMIS/INV schema) |
| `V_EMPLOYEE_INFO` | 1 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | pharmacy_inventory domain table |
| `V_INV_TRANSFER_ISSUED` | 1 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | pharmacy_inventory domain table |
| `V_INV_TRANSFER_ISSUED_DETAILS` | 1 | `pharmacy_inventory` | **No (cross-schema/view)** | **MISSING** | pharmacy_inventory domain table |
| `OTOCURNC` | 1 | `pharmacy_inventory` | Yes | Yes | Scheduled order occurrences / medication administration times |
| `OTORDERS` | 1 | `pharmacy_inventory` | Yes | Yes | Patient clinical and medication orders |
| `PYADMROT` | 1 | `pharmacy_inventory` | Yes | Yes | Drug administration routes lookup table (oral, IV, etc.) |

## 4. Complete Column Semantic Label Dictionary (All Production `TABLE.COLUMN` References)

All **362** qualified `TABLE.COLUMN` references extracted from the 57 reports, grouped by table (ordered by table usage frequency), with inferred semantic role, Oracle data type, data-return label, and current RAG seed coverage.

### `TYHSPTAL` — `outpatient` (52 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `HSHSCD` | 33 | `VARCHAR2` | `tenant_key` | Yes | Hospital code (hscd) |
| `HSHSNA` | 28 | `VARCHAR2` | `name_ar` | Yes | Hospital name (Arabic) [aliased as `TYHSPTAL_HSHSNA`] |
| `HSHSNL` | 28 | `VARCHAR2` | `name_en` | Yes | Hospital name (English) [aliased as `TYHSPTAL_HSHSNL`] |

### `AMPATBIO` — `patient_accounting` (29 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PBMEDN` | 14 | `NUMBER` | `attribute` | Yes | Patient medical record number (MRN) |
| `PBPTNA` | 9 | `VARCHAR2` | `name_ar` | Yes | Patient name (Arabic) [aliased as `AMPATBIO_PBPTNA`] |
| `PBPTNL` | 9 | `VARCHAR2` | `name_en` | Yes | Patient name (English) [aliased as `AMPATBIO_PBPTNL`] |
| `PBSXCD` | 3 | `VARCHAR2` | `code` | Yes | Patient gender/sex code (FK to TYSEXCOD.SXSXCD) |
| `PBPDOB` | 1 | `DATE` | `date` | **No** | Date of birth |

### `AMFINCAT` — `patient_accounting` (25 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `FCFCCD` | 12 | `VARCHAR2` | `code` | Yes | Financial category code (fin_cat) [aliased as `AMFINCAT_FCFCCD`] |
| `FCHSCD` | 12 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `FCFCNA` | 9 | `VARCHAR2` | `name_ar` | Yes | Financial category name (Arabic) [aliased as `AMFINCAT_FCFCNA`] |
| `FCFCNL` | 9 | `VARCHAR2` | `name_en` | Yes | Financial category name (English) [aliased as `AMFINCAT_FCFCNL`] |
| `FCIOFG` | 9 | `VARCHAR2` | `attribute` | Yes | Patient type flag (I/O/B) |
| `FCICN` | 1 | `VARCHAR2` | `attribute` | **No** | Column FCICN on AMFINCAT |

### `AMDOCMST` — `outpatient` (22 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DMDRN` | 14 | `NUMBER` | `attribute` | Yes | Doctor code (doctor / drcd) |
| `DMHSCD` | 10 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `DMDRNL` | 9 | `VARCHAR2` | `name_en` | Yes | Doctor name (English) [aliased as `DOCTOR_NAME`] |
| `DMDRNA` | 8 | `VARCHAR2` | `name_ar` | Yes | Doctor name (Arabic) |
| `DMACTV` | 1 | `VARCHAR2` | `attribute` | Yes | Active flag |
| `DMMSCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in AMDOCMST |

### `AMCHARGE` — `patient_accounting` (19 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `CHHSCD` | 13 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `CHCHIT` | 11 | `VARCHAR2` | `attribute` | Yes | Charge item code |
| `CHITNA` | 9 | `VARCHAR2` | `name_ar` | Yes | Charge item name (Arabic) [aliased as `AMCHARGE_CHITNA`] |
| `CHITNL` | 9 | `VARCHAR2` | `name_en` | Yes | Charge item name (English) [aliased as `AMCHARGE_CHITNL`] |
| `CHDPCD` | 2 | `NUMBER` | `code` | **No** | Department code |
| `CHACTV` | 1 | `VARCHAR2` | `attribute` | Yes | Active flag |
| `CHGLCS` | 1 | `VARCHAR2` | `attribute` | Yes | GL cost center / department code (FK to TYDEPART.DPDPCD) |

### `BMAPNBOK` — `outpatient` (18 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ABHSCD` | 14 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code (hscd) |
| `ABRSCD` | 11 | `VARCHAR2` | `code` | Yes | Resource code (FK to BMRSCMST.RMRCCD / BMPHYSICALRES.PRRSCD) [aliased as `BMAPNBOK_ABRSCD, RESOURCE_SHORT_CODE |
| `ABCLCD` | 10 | `VARCHAR2` | `code` | Yes | Clinic code (FK to TYCLINIC.CLCLCD) |
| `ABDRN` | 10 | `NUMBER` | `attribute` | Yes | Doctor code (FK to AMDOCMST.DMDRN) [aliased as `BMAPNBOK_ABDRN`] |
| `ABMEDN` | 10 | `NUMBER` | `attribute` | Yes | Patient medical record number (FK to AMPATBIO.PBMEDN) [aliased as `BMAPNBOK_ABMEDN`] |
| `ABNMBR` | 10 | `NUMBER` | `attribute` | Yes | Appointment booking number (PK) |
| `ABDATE` | 7 | `DATE` | `date` | **No** | Date value |
| `ABPTAK` | 5 | `VARCHAR2` | `attribute` | Yes | Appointment status code (FK to BYAPNSTS.ASASCD) |
| `ABBGTM` | 4 | `NUMBER` | `time` | **No** | Bmapnbok Abbgtm (Time) |
| `ABFCCD` | 4 | `VARCHAR2` | `code` | Yes | Financial category code (FK to AMFINCAT.FCFCCD) [aliased as `BMAPNBOK_ABFCCD`] |
| `ABACTN` | 3 | `NUMBER` | `attribute` | **No** | Patient account number [aliased as `BMAPNBOK_ABACTN`] |
| `ABCASN` | 3 | `NUMBER` | `attribute` | **No** | Case / admission number |
| `ABFORA` | 3 | `VARCHAR2` | `attribute` | **No** | Column ABFORA on BMAPNBOK |
| `ABNSLT` | 2 | `NUMBER` | `attribute` | **No** | Column ABNSLT on BMAPNBOK |
| `ABRFCD` | 2 | `VARCHAR2` | `code` | Yes | Referral source code (FK to TYREFRAL.RFRFCD) [aliased as `BMAPNBOK_ABRFCD`] |
| `ABSPCD` | 2 | `VARCHAR2` | `code` | Yes | Doctor specialty code (FK to TYDOCSPC.DODOCD) |
| `ABEDTM` | 1 | `NUMBER` | `time` | **No** | Time in BMAPNBOK |
| `ABPRCD` | 1 | `VARCHAR2` | `code` | **No** | Procedure code |
| `ABUSID` | 1 | `VARCHAR2` | `identifier` | **No** | Unique Identifier in BMAPNBOK |

### `AHTRNHST` — `patient_accounting` (16 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `THCNLD` | 7 | `VARCHAR2` | `flag` | Yes | Cancelled flag (NULL = active, not cancelled) |
| `THHSCD` | 7 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code (hscd) |
| `THIOP` | 7 | `VARCHAR2` | `attribute` | Yes | Patient type I=Inpatient / O=Outpatient (patient_type) [aliased as `AHTRNHST_THIOP`] |
| `THACTN` | 6 | `NUMBER` | `attribute` | Yes | Patient account number (account_no) [aliased as `AHTRNHST_THACTN`] |
| `THFCCD` | 6 | `VARCHAR2` | `code` | Yes | Financial category code (FK to AMFINCAT.FCFCCD) [aliased as `AHTRNHST_THFCCD`] |
| `THHSLT` | 6 | `NUMBER` | `attribute` | Yes | Company / insurance due / credit amount [aliased as `AHTRNHST_THHSLT, COMPANY_AMOUNT`] |
| `THMEDN` | 6 | `NUMBER` | `attribute` | Yes | Patient medical record number (medical_no) [aliased as `AHTRNHST_THMEDN`] |
| `THCHIT` | 5 | `VARCHAR2` | `attribute` | Yes | Charge item code (FK to AMCHARGE.CHCHIT) [aliased as `AHTRNHST_THCHIT`] |
| `THPTAM` | 5 | `NUMBER` | `amount` | Yes | Patient due / patient share amount [aliased as `AHTRNHST_THPTAM, PATIENT_AMOUNT`] |
| `THTTAM` | 5 | `NUMBER` | `amount` | Yes | Total gross amount / revenue [aliased as `AHTRNHST_THTTAM`] |
| `THUSIP` | 5 | `VARCHAR2` | `attribute` | Yes | User ID who entered transaction (FK to TYUSRPRF.USUSID) [aliased as `AHTRNHST_THUSIP`] |
| `THQTY` | 4 | `NUMBER` | `quantity` | Yes | Quantity [aliased as `AHTRNHST_THQTY`] |
| `THTYPE` | 4 | `VARCHAR2` | `category` | Yes | Transaction type (P = payment) [aliased as `AHTRNHST_THTYPE`] |
| `THCRDT` | 3 | `DATE` | `date` | Yes | Credit date [aliased as `AHTRNHST_THCRDT`] |
| `THDATE` | 3 | `DATE` | `date` | Yes | Transaction date (from_date / to_date) |
| `THDPCD` | 3 | `NUMBER` | `code` | Yes | Department code (department_code) [aliased as `AHTRNHST_THDPCD`] |
| `THTTPR` | 3 | `NUMBER` | `attribute` | Yes | General total price |
| `THBTNO` | 2 | `VARCHAR2` | `identifier` | **No** | BATCH NO IN CASE OF PHARMACY CHARGE |
| `THDRN` | 2 | `NUMBER` | `attribute` | Yes | Doctor code (FK to AMDOCMST.DMDRN) |
| `THHSAM` | 2 | `NUMBER` | `amount` | **No** | hospital part [aliased as `AHTRNHST_THHSAM`] |
| `THICN` | 2 | `VARCHAR2` | `attribute` | Yes | Insurance company code (FK to INSURANCE_COMPANY_VIEW.CODE) |
| `THPTDS` | 2 | `NUMBER` | `attribute` | Yes | Patient contract discount |
| `THRSCD` | 2 | `VARCHAR2` | `code` | Yes | Reason code [aliased as `AHTRNHST_THRSCD`] |
| `THCLCD` | 1 | `VARCHAR2` | `code` | Yes | Clinic code (FK to TYCLINIC.CLCLCD) [aliased as `AHTRNHST_THCLCD`] |
| `THCRDR` | 1 | `VARCHAR2` | `attribute` | Yes | Credit indicator (non-null for credit transactions) |
| `THCRDS` | 1 | `NUMBER` | `attribute` | Yes | Credit discount |
| `THCSDS` | 1 | `NUMBER` | `attribute` | Yes | Cash discount |
| `THCSHR` | 1 | `VARCHAR2` | `attribute` | Yes | Cash receipt/cashier indicator (non-null for cash transactions) |
| `THFNNM` | 1 | `VARCHAR2` | `attribute` | **No** | function name (appointment,.....) |
| `THNSCD` | 1 | `VARCHAR2` | `code` | **No** | nurse station code( in case of in patient charge) |
| `THSRCD` | 1 | `NUMBER` | `code` | Yes | Service code |
| `THTRNN` | 1 | `NUMBER` | `attribute` | **No** | trunsaction number |
| `THUTPR` | 1 | `NUMBER` | `attribute` | Yes | Unit price |

### `DATE_FORMAT_MASK` — `outpatient` (15 reports | MISSING from Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ACT` | 5 | `VARCHAR2` | `attribute` | **No** | Column ACT on DATE_FORMAT_MASK |
| `FORMAT_MASK_PB` | 5 | `VARCHAR2` | `attribute` | **No** | Column FORMAT_MASK_PB on DATE_FORMAT_MASK |

### `BMPHYSICALRES` — `outpatient` (14 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PRHSCD` | 7 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `PRRSCD` | 7 | `VARCHAR2` | `code` | Yes | Physical resource code |
| `PRRSNA` | 7 | `VARCHAR2` | `name_ar` | **No** | Resource Name Arabic [aliased as `BMPHYSICALRES_PRRSNA`] |
| `PRRSNL` | 7 | `VARCHAR2` | `name_en` | **No** | RESOURCE NAME LATIN [aliased as `BMPHYSICALRES_PRRSNL`] |

### `TYCLINIC` — `outpatient` (13 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `CLCLCD` | 11 | `VARCHAR2` | `code` | Yes | Clinic code |
| `CLHSCD` | 10 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `CLCLNA` | 8 | `VARCHAR2` | `name_ar` | **No** | Arabic name / description [aliased as `CLINIC_NAME_AR`] |
| `CLCLNL` | 8 | `VARCHAR2` | `name_en` | **No** | English name / description [aliased as `CLINIC_NAME_EN`] |
| `CLTMST` | 1 | `NUMBER` | `attribute` | **No** | Column CLTMST on TYCLINIC |

### `BMRSCMST` — `outpatient` (12 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `RMHSCD` | 7 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `RMRCCD` | 7 | `VARCHAR2` | `code` | Yes | Resource code |
| `RMRCNM` | 3 | `VARCHAR2` | `attribute` | **No** | Bmrscmst Rmrcnm |
| `RMWSID` | 3 | `VARCHAR2` | `identifier` | **No** | Site Id (Unique Identifier) |
| `RMACTV` | 2 | `VARCHAR2` | `attribute` | **No** | Active status flag |
| `RMRCNA` | 1 | `VARCHAR2` | `name_ar` | **No** | Arabic name / description [aliased as `BMRSCMST_RMRCNA`] |

### `TYUSRPRF` — `patient_accounting` (12 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `USUSID` | 7 | `VARCHAR2` | `identifier` | Yes | User ID (USER_ID / user_code) |
| `USEPNA` | 6 | `VARCHAR2` | `name_ar` | Yes | User full name (Arabic) [aliased as `USER_NAME_AR`] |
| `USEPNL` | 6 | `VARCHAR2` | `name_en` | Yes | User full name (English) [aliased as `USER_NAME_ENG`] |
| `USHSCD` | 1 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |

### `AMPATBIO_EXTEN` — `outpatient` (11 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PBMEDN` | 6 | `NUMBER` | `attribute` | Yes | Patient medical record number (FK to AMPATBIO.PBMEDN) |
| `PBNTCD` | 3 | `VARCHAR2` | `code` | Yes | Nationality code (FK to TYNATION.NANTCD) |
| `PBIDN` | 1 | `VARCHAR2` | `attribute` | **No** | Column PBIDN on AMPATBIO_EXTEN |
| `PBIDTP` | 1 | `VARCHAR2` | `date` | **No** | Date Field in AMPATBIO_EXTEN |
| `PBMACD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in AMPATBIO_EXTEN |
| `PBPLCY` | 1 | `VARCHAR2` | `attribute` | **No** | Column PBPLCY on AMPATBIO_EXTEN |
| `PBPTOC` | 1 | `VARCHAR2` | `attribute` | **No** | Column PBPTOC on AMPATBIO_EXTEN |
| `PBRECD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in AMPATBIO_EXTEN |

### `BMMORPRC` — `outpatient` (11 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `MPNMBR` | 8 | `NUMBER` | `attribute` | Yes | Appointment booking number (FK to BMAPNBOK.ABNMBR) |
| `MPHSCD` | 7 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `MPPRCD` | 6 | `VARCHAR2` | `code` | Yes | Procedure code (FK to TYPRCCOD.PCPCCD) |
| `MPCHIT` | 5 | `VARCHAR2` | `attribute` | Yes | Charge item code |
| `MPRSCD` | 3 | `VARCHAR2` | `code` | Yes | Resource code |
| `MPFUTP` | 2 | `VARCHAR2` | `attribute` | **No** | Column MPFUTP on BMMORPRC |
| `MPCLCD` | 1 | `VARCHAR2` | `code` | **No** | Clinic Code |

### `PMDRGMST` — `pharmacy_inventory` (9 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DUDRCD` | 8 | `VARCHAR2` | `code` | Yes | Drug / item code (charge item) [aliased as `DRUG_CODE`] |
| `DUHSCD` | 7 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `DUBRNM` | 6 | `VARCHAR2` | `attribute` | **No** | Drug Name |
| `DUPKQY` | 2 | `NUMBER` | `attribute` | **No** | Column DUPKQY on PMDRGMST |
| `DUDUTP` | 1 | `VARCHAR2` | `attribute` | **No** | Column DUDUTP on PMDRGMST |
| `DUIVUT` | 1 | `VARCHAR2` | `attribute` | **No** | Column DUIVUT on PMDRGMST |
| `DUMNPK` | 1 | `VARCHAR2` | `attribute` | **No** | Column DUMNPK on PMDRGMST |
| `PMDRGMST_ID` | 1 | `VARCHAR2` | `identifier` | **No** | Unique Identifier in PMDRGMST |

### `AMPATACT` — `inpatient` (8 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PAHSCD` | 6 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `PAMEDN` | 6 | `NUMBER` | `attribute` | Yes | Patient medical record number |
| `PACASN` | 5 | `NUMBER` | `attribute` | **No** | Case / admission number |
| `PAACTN` | 4 | `NUMBER` | `attribute` | Yes | Patient account number |
| `PAIOFG` | 4 | `VARCHAR2` | `attribute` | Yes | Patient type (I/O) |
| `PAFCCD` | 3 | `VARCHAR2` | `code` | Yes | Financial category code |
| `PAADDT` | 1 | `DATE` | `date` | Yes | Admission date |
| `PADHDT` | 1 | `DATE` | `date` | Yes | Discharge date |
| `PAFNBF` | 1 | `VARCHAR2` | `attribute` | Yes | Final bill flag (Y = has final bill) |

### `INV_STP_WAREHOUSE` — `pharmacy_inventory` (8 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `BRANCH_ID` | 7 | `—` | `identifier` | **No** | Unique Identifier in INV_STP_WAREHOUSE |
| `ARABIC_NAME` | 6 | `—` | `name_ar` | **No** | Phphna, Dpdpna (Arabic Name / Description) |
| `LATIN_NAME` | 6 | `—` | `name_ar` | **No** | Phphnl, Dpdpnl (Arabic Name / Description) |
| `WAREHOUSE_CODE` | 6 | `—` | `attribute` | **No** | Column WAREHOUSE_CODE on INV_STP_WAREHOUSE |
| `WAREHOUSE_ID` | 6 | `—` | `identifier` | **No** | Unique Identifier in INV_STP_WAREHOUSE |

### `DMS_STP_BRANCH` — `pharmacy_inventory` (8 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `BRANCH_CODE` | 8 | `—` | `attribute` | **No** | Column BRANCH_CODE on DMS_STP_BRANCH |
| `LOGO_CONTENT` | 5 | `—` | `attribute` | **No** | Column LOGO_CONTENT on DMS_STP_BRANCH |
| `BRANCH_ID` | 3 | `—` | `identifier` | **No** | Unique Identifier in DMS_STP_BRANCH |

### `AMNRSSTN` — `inpatient` (6 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `NSNSCD` | 5 | `VARCHAR2` | `code` | Yes | Nursing station code [aliased as `STATION_CODE`] |
| `NSNSNA` | 5 | `VARCHAR2` | `name_ar` | Yes | Nursing station name (Arabic) |
| `NSNSNL` | 5 | `VARCHAR2` | `name_en` | Yes | Nursing station name (English) |
| `NSHSCD` | 4 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `NSACTV` | 2 | `VARCHAR2` | `attribute` | Yes | Active flag ('A' = active) |

### `TYDEPART` — `patient_accounting` (6 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DPDPCD` | 5 | `NUMBER` | `code` | Yes | Department code (department_code / dpcd) |
| `DPHSCD` | 5 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `DPDPNA` | 3 | `VARCHAR2` | `name_ar` | Yes | Department name (Arabic) [aliased as `PCNAMA`] |
| `DPDPNL` | 3 | `VARCHAR2` | `name_en` | Yes | Department name (English) [aliased as `PCNAML`] |

### `INV_STP_UNITS` — `pharmacy_inventory` (6 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ARABIC_NAME` | 6 | `—` | `name_ar` | **No** | Pkpkna, Unit Arabic Name (Arabic Name / Description) |
| `LATIN_NAME` | 6 | `—` | `name_ar` | **No** | Pkpknl, Unit Latin Name (Arabic Name / Description) |
| `UNIT_ID` | 6 | `—` | `identifier` | **No** | Unique Identifier in INV_STP_UNITS |

### `INV_TRN_TRANSACTION_WAREHOUSE` — `pharmacy_inventory` (6 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `BRANCH_ID` | 4 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_WAREHOUSE |
| `LOT_CONTROL_NUMBER` | 4 | `—` | `quantity` | **No** | Psbtn (Quantity / Count) |
| `WAREHOUSE_ID` | 4 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_WAREHOUSE |
| `ITEM_ID` | 3 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_WAREHOUSE |
| `LOT_EXPIRATION_DATE` | 3 | `—` | `date` | **No** | Date in INV_TRN_TRANSACTION_WAREHOUSE |
| `ACTUAL_COST` | 2 | `—` | `amount` | **No** | Monetary Amount in INV_TRN_TRANSACTION_WAREHOUSE |
| `INPATIENT_PRICE` | 1 | `—` | `amount` | **No** | Pscupr (Monetary Amount) |
| `LAST_TRANSACTION_DATE` | 1 | `—` | `date` | **No** | Date in INV_TRN_TRANSACTION_WAREHOUSE |
| `MAIN_ITEM_UNIT_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_WAREHOUSE |
| `OUTPATIENT_PRICE` | 1 | `—` | `amount` | **No** | Monetary Amount in INV_TRN_TRANSACTION_WAREHOUSE |
| `QUANTITY_ON_HAND` | 1 | `—` | `attribute` | **No** | Pshnqy |

### `AJDADMIT` — `inpatient` (5 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DAACTN` | 2 | `NUMBER` | `attribute` | Yes | Patient account number |
| `DABDC2` | 2 | `VARCHAR2` | `attribute` | Yes | Secondary/destination bed code |
| `DABDCD` | 2 | `VARCHAR2` | `code` | Yes | Bed code |
| `DADATE` | 2 | `DATE` | `date` | Yes | Movement date/time |
| `DAHSCD` | 2 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code (hscd) |
| `DAMEDN` | 2 | `NUMBER` | `attribute` | Yes | Patient medical record number |
| `DANSC2` | 2 | `VARCHAR2` | `attribute` | Yes | Secondary/destination nursing station code |
| `DANSCD` | 2 | `VARCHAR2` | `code` | Yes | Nursing station code (FK to AMNRSSTN.NSNSCD) |
| `DARMC2` | 2 | `NUMBER` | `attribute` | Yes | Secondary/destination room code |
| `DARMCD` | 2 | `NUMBER` | `code` | Yes | Room code |
| `DASTUS` | 2 | `VARCHAR2` | `attribute` | Yes | Movement status (A/E/N/T/S/Z/R occupied, D/H/V/C/X/Q discharged/vacated) |
| `DATRNN` | 2 | `NUMBER` | `attribute` | Yes | Movement sequence number |
| `DAACCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in AJDADMIT |

### `AMCASDTA` — `inpatient` (5 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `CSCASN` | 2 | `NUMBER` | `attribute` | Yes | Inpatient case number (casn) |
| `CSDHCD` | 2 | `VARCHAR2` | `code` | **No** | Code / Identifier in AMCASDTA |
| `CSDRN` | 2 | `NUMBER` | `attribute` | Yes | Attending doctor code (FK to AMDOCMST.DMDRN) |
| `CSHSCD` | 2 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code (hscd) |
| `CSMEDN` | 2 | `NUMBER` | `attribute` | Yes | Patient medical record number (medical_no) |

### `TYSEXCOD` — `patient_accounting` (5 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `SXSXCD` | 2 | `VARCHAR2` | `code` | Yes | Gender/sex code |

### `PHTRNHST` — `pharmacy_inventory` (5 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PTBTN` | 4 | `VARCHAR2` | `attribute` | **No** | Column PTBTN on PHTRNHST |
| `PTDRCD` | 4 | `VARCHAR2` | `code` | **No** | Code / Identifier in PHTRNHST |
| `PTHSCD` | 4 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |
| `PTPHCD` | 4 | `VARCHAR2` | `code` | **No** | Pharmacy Code (Code / Identifier) |
| `PTTRNN` | 4 | `NUMBER` | `attribute` | **No** | Column PTTRNN on PHTRNHST |
| `PTCRDT` | 3 | `DATE` | `date` | **No** | Creation date |
| `PTMEDN` | 3 | `NUMBER` | `attribute` | **No** | Patient medical record number (MRN) |
| `PTQTY` | 3 | `NUMBER` | `quantity` | **No** | Quantity in PHTRNHST |
| `PTTYPE` | 3 | `VARCHAR2` | `category` | **No** | Type / Category Code in PHTRNHST |
| `PTUNIT` | 3 | `VARCHAR2` | `attribute` | **No** | Column PTUNIT on PHTRNHST |
| `PTACTN` | 2 | `NUMBER` | `attribute` | **No** | Patient account number |
| `PTCOST` | 2 | `NUMBER` | `amount` | **No** | Monetary Amount in PHTRNHST |
| `PTPHC2` | 2 | `VARCHAR2` | `attribute` | **No** | Column PTPHC2 on PHTRNHST |
| `PTPTAM` | 2 | `NUMBER` | `amount` | **No** | Patient due / share amount [aliased as `PRICE`] |
| `PTSUPL` | 2 | `VARCHAR2` | `attribute` | **No** | Column PTSUPL on PHTRNHST |
| `PTUSIP` | 2 | `VARCHAR2` | `attribute` | **No** | User ID who entered/created record |
| `PTCOMT` | 1 | `VARCHAR2` | `attribute` | **No** | Comment |
| `PTDOC` | 1 | `VARCHAR2` | `attribute` | **No** | Column PTDOC on PHTRNHST |
| `PTDPRT` | 1 | `NUMBER` | `attribute` | **No** | Column PTDPRT on PHTRNHST |
| `PTDRN` | 1 | `NUMBER` | `attribute` | **No** | Column PTDRN on PHTRNHST |
| `PTHSAM` | 1 | `NUMBER` | `amount` | **No** | Monetary Amount in PHTRNHST |
| `PTIOFG` | 1 | `VARCHAR2` | `attribute` | **No** | Patient type |
| `PTMTTM` | 1 | `DATE` | `time` | **No** | Time in PHTRNHST |
| `PTSPCD` | 1 | `VARCHAR2` | `code` | **No** | Specialty code |
| `PTTTAM` | 1 | `NUMBER` | `amount` | **No** | Total gross amount |

### `BMRSCPRC` — `outpatient` (5 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `RPFLUP` | 3 | `VARCHAR2` | `attribute` | **No** | Column RPFLUP on BMRSCPRC |
| `RPHSCD` | 3 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |
| `RPPRCD` | 3 | `VARCHAR2` | `code` | **No** | Procedure code |
| `RPRCCD` | 3 | `VARCHAR2` | `code` | **No** | Code / Identifier in BMRSCPRC |
| `RPCHIT` | 2 | `VARCHAR2` | `attribute` | **No** | Charge item code |

### `TYPRCCOD` — `outpatient` (5 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PCPCCD` | 3 | `VARCHAR2` | `code` | Yes | Procedure code |
| `PCPCSP` | 2 | `VARCHAR2` | `attribute` | **No** | Column PCPCSP on TYPRCCOD |
| `PCPCNA` | 1 | `VARCHAR2` | `name_ar` | **No** | Arabic name / description [aliased as `TYPRCCOD_PCPCNA`] |
| `PCPCNL` | 1 | `VARCHAR2` | `name_en` | **No** | English name / description [aliased as `TYPRCCOD_PCPCNL`] |

### `AMRABMST` — `inpatient` (4 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `RBACTV` | 2 | `VARCHAR2` | `attribute` | Yes | Active flag ('A' = active bed) |
| `RBBDCD` | 2 | `VARCHAR2` | `code` | Yes | Bed code |
| `RBHSCD` | 2 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `RBNSCD` | 2 | `VARCHAR2` | `code` | Yes | Nursing station code (FK to AMNRSSTN.NSNSCD) |
| `RBRMCD` | 2 | `NUMBER` | `code` | Yes | Room code [aliased as `ROOM_`] |
| `STATION_CODE` | 2 | `—` | `attribute` | **No** | Column STATION_CODE on AMRABMST |
| `TOTAL_BEDS` | 2 | `—` | `attribute` | **No** | Column TOTAL_BEDS on AMRABMST |

### `INV_STP_ITEM_MASTER` — `pharmacy_inventory` (4 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ITEM_CODE` | 4 | `—` | `attribute` | **No** | Column ITEM_CODE on INV_STP_ITEM_MASTER |
| `ITEM_ID` | 4 | `—` | `identifier` | **No** | Unique Identifier in INV_STP_ITEM_MASTER |
| `BRANCH_ID` | 3 | `—` | `identifier` | **No** | Unique Identifier in INV_STP_ITEM_MASTER |
| `ARABIC_NAME` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in INV_STP_ITEM_MASTER |
| `DOSAGE_FORM` | 1 | `—` | `attribute` | **No** | Column DOSAGE_FORM on INV_STP_ITEM_MASTER |
| `INVENTORY_UNIT` | 1 | `—` | `attribute` | **No** | Column INVENTORY_UNIT on INV_STP_ITEM_MASTER |
| `LATIN_NAME` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in INV_STP_ITEM_MASTER |
| `OUTPATIENT_PRICE` | 1 | `—` | `amount` | **No** | Monetary Amount in INV_STP_ITEM_MASTER |
| `PACKAGE_SIZE` | 1 | `—` | `attribute` | **No** | Column PACKAGE_SIZE on INV_STP_ITEM_MASTER |
| `UNIT` | 1 | `—` | `attribute` | **No** | Column UNIT on INV_STP_ITEM_MASTER |

### `BMAPNCMT` — `outpatient` (3 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ACNMBR` | 3 | `NUMBER` | `attribute` | **No** | Column ACNMBR on BMAPNCMT |
| `ACHSCD` | 2 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |
| `ACCMNT` | 1 | `VARCHAR2` | `attribute` | **No** | Bmapncmt Accmnt |

### `MJBAKBON` — `inpatient` (3 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `BBCASN` | 2 | `NUMBER` | `attribute` | Yes | Inpatient case number |
| `BBHSCD` | 2 | `VARCHAR2` | `tenant_key` | Yes | Hospital / tenant code |
| `BBKEY1` | 2 | `VARCHAR2` | `attribute` | Yes | Primary code (FK to TYDGNCOD.DGDGCD for diagnosis) |
| `BBMEDN` | 2 | `NUMBER` | `attribute` | Yes | Patient medical record number |

### `TYDGNCOD` — `inpatient` (3 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DGDGCD` | 2 | `VARCHAR2` | `code` | Yes | Diagnosis code |

### `TYNATION` — `patient_accounting` (3 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `NANTCD` | 3 | `VARCHAR2` | `code` | Yes | Nationality code (nationality_code) |
| `NANANA` | 2 | `VARCHAR2` | `name_ar` | Yes | Nationality name (Arabic) |
| `NANANL` | 2 | `VARCHAR2` | `name_en` | Yes | Nationality name (English) |

### `BMCLNPRC` — `outpatient` (3 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `CPCHIT` | 3 | `VARCHAR2` | `attribute` | **No** | Charge Item |
| `CPCLCD` | 3 | `VARCHAR2` | `code` | **No** | Clinical Code |
| `CPPRCD` | 3 | `VARCHAR2` | `code` | **No** | Procedure Code |
| `CPHSCD` | 2 | `VARCHAR2` | `tenant_key` | **No** | Hospital Code |
| `CPACTV` | 1 | `VARCHAR2` | `attribute` | **No** | Active status flag |
| `CPFLUP` | 1 | `VARCHAR2` | `attribute` | **No** | Follow Up Falg |

### `TYREFRAL` — `outpatient` (3 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `RFRFCD` | 2 | `VARCHAR2` | `code` | Yes | Referral source code |
| `RFRFNA` | 1 | `VARCHAR2` | `name_ar` | **No** | Arabic name / description [aliased as `TYREFRAL_RFRFNA`] |
| `RFRFNL` | 1 | `VARCHAR2` | `name_en` | **No** | English name / description [aliased as `TYREFRAL_RFRFNL`] |

### `INSURANCE_COMPANY_VIEW` — `patient_accounting` (3 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `CODE` | 3 | `VARCHAR2` | `attribute` | Yes | Insurance company code (insurance_comp) |
| `HOSPITAL_CODE` | 3 | `VARCHAR2` | `attribute` | Yes | Hospital / tenant code |
| `NAME_ARABIC` | 3 | `VARCHAR2` | `name_ar` | Yes | Insurance company name (Arabic) |
| `NAME_LATIN` | 3 | `VARCHAR2` | `attribute` | Yes | Insurance company name (English) |

### `MMARCHIVE` — `outpatient_or` (2 reports | MISSING from Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `MIMAGE` | 2 | `VARCHAR2` | `attribute` | **No** | Column MIMAGE on MMARCHIVE |
| `MR` | 2 | `NUMBER` | `attribute` | **No** | Column MR on MMARCHIVE |

### `TYDSCHRG` — `patient_accounting` (2 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DHDHCD` | 2 | `VARCHAR2` | `code` | **No** | Code / Identifier in TYDSCHRG |

### `TYMEDSRV` — `inpatient` (2 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `MSHSCD` | 1 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |
| `MSMSCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in TYMEDSRV |
| `MSMSNA` | 1 | `VARCHAR2` | `name_ar` | Yes | Medical service name (Arabic) |
| `MSMSNL` | 1 | `VARCHAR2` | `name_en` | Yes | Medical service name (English) |

### `ACR_STP_CUSTOMER` — `patient_accounting` (2 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `BRANCH_CODE` | 2 | `—` | `attribute` | **No** | Column BRANCH_CODE on ACR_STP_CUSTOMER |
| `BRANCH_ID` | 2 | `—` | `identifier` | **No** | Unique Identifier in ACR_STP_CUSTOMER |
| `CUSTOMER_CODE` | 2 | `—` | `attribute` | **No** | Column CUSTOMER_CODE on ACR_STP_CUSTOMER |
| `CUSTOMER_ID` | 2 | `—` | `identifier` | **No** | Unique Identifier in ACR_STP_CUSTOMER |

### `TYDOCSPC` — `outpatient` (2 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DODOCD` | 1 | `VARCHAR2` | `code` | Yes | Doctor specialty code |

### `HMIS_DEPT` — `general_hmis` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DPCD` | 1 | `—` | `code` | **No** | Code / Identifier in HMIS_DEPT |
| `DPNM_A` | 1 | `—` | `name_ar` | **No** | Arabic Label / Name in HMIS_DEPT |
| `DPNM_L` | 1 | `—` | `name_en` | **No** | English Label / Name in HMIS_DEPT |

### `HMIS_DOCTORS` — `general_hmis` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DRCD` | 1 | `—` | `code` | **No** | Code / Identifier in HMIS_DOCTORS |
| `DRNM_A` | 1 | `—` | `name_ar` | **No** | Arabic Label / Name in HMIS_DOCTORS |
| `DRNM_L` | 1 | `—` | `name_en` | **No** | English Label / Name in HMIS_DOCTORS |

### `HMIS_HOSP` — `general_hmis` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `HSCD` | 1 | `—` | `tenant_key` | **No** | Hospital Code (Tenant Key) in HMIS_HOSP |
| `HSHSNA` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in HMIS_HOSP |
| `HSHSNL` | 1 | `—` | `name_en` | **No** | English Name / Description in HMIS_HOSP |

### `HMIS_INSURANCE` — `general_hmis` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ICN` | 1 | `—` | `attribute` | **No** | Column ICN on HMIS_INSURANCE |
| `ICN_NAME_A` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in HMIS_INSURANCE |
| `ICN_NAME_L` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in HMIS_INSURANCE |

### `HMIS_PATIENTS` — `general_hmis` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PAT_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in HMIS_PATIENTS |
| `PAT_NAME_A` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in HMIS_PATIENTS |
| `PAT_NAME_L` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in HMIS_PATIENTS |

### `HMIS_VISITS` — `general_hmis` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DPCD` | 1 | `—` | `code` | **No** | Code / Identifier in HMIS_VISITS |
| `DRCD` | 1 | `—` | `code` | **No** | Code / Identifier in HMIS_VISITS |
| `GROSS_AMT` | 1 | `—` | `amount` | **No** | Monetary Amount in HMIS_VISITS |
| `HSCD` | 1 | `—` | `tenant_key` | **No** | Hospital Code (Tenant Key) in HMIS_VISITS |
| `ICN` | 1 | `—` | `attribute` | **No** | Column ICN on HMIS_VISITS |
| `NET_AMT` | 1 | `—` | `amount` | **No** | Monetary Amount in HMIS_VISITS |
| `PAT_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in HMIS_VISITS |
| `PAT_SHARE` | 1 | `—` | `attribute` | **No** | Column PAT_SHARE on HMIS_VISITS |
| `VISIT_DT` | 1 | `—` | `date` | **No** | Date in HMIS_VISITS |
| `VISIT_NO` | 1 | `—` | `identifier` | **No** | Reference / Document Number in HMIS_VISITS |

### `TYACOMOD` — `inpatient` (1 reports | MISSING from Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ACACCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in TYACOMOD |

### `TYIDNTYP` — `inpatient` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ITIDTP` | 1 | `VARCHAR2` | `date` | **No** | Date Field in TYIDNTYP |

### `TYRELIGN` — `inpatient` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `RERECD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in TYRELIGN |

### `INV_TRN_TRANSACTION_DETAIL` — `pharmacy_inventory` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ACTIVE` | 1 | `—` | `attribute` | **No** | Column ACTIVE on INV_TRN_TRANSACTION_DETAIL |
| `BRANCH_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_DETAIL |
| `MODULE_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_DETAIL |
| `TRANSACTION_DOCUMENT_DATE` | 1 | `—` | `date` | **No** | Date in INV_TRN_TRANSACTION_DETAIL |
| `TRANSACTION_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_DETAIL |
| `TRANSACTION_TOTAL_ITEM_COST` | 1 | `—` | `amount` | **No** | Monetary Amount in INV_TRN_TRANSACTION_DETAIL |
| `TRANSACTION_TYPE` | 1 | `—` | `category` | **No** | Type / Category Code in INV_TRN_TRANSACTION_DETAIL |
| `WAREHOUSE_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_DETAIL |

### `BYAPNSTS` — `outpatient` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ASASCD` | 1 | `VARCHAR2` | `code` | Yes | Appointment status code |

### `BMDLYSCD` — `outpatient` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DSBGTM` | 1 | `NUMBER` | `time` | **No** | Time in BMDLYSCD |
| `DSCLCD` | 1 | `VARCHAR2` | `code` | **No** | Clinic code |
| `DSDOW` | 1 | `VARCHAR2` | `attribute` | **No** | Column DSDOW on BMDLYSCD |
| `DSEDTM` | 1 | `NUMBER` | `time` | **No** | Time in BMDLYSCD |
| `DSHSCD` | 1 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |
| `DSRCCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in BMDLYSCD |
| `PTBGTM` | 1 | `—` | `time` | **No** | Time in BMDLYSCD |
| `PTCLCD` | 1 | `—` | `code` | **No** | Code / Identifier in BMDLYSCD |
| `PTDOW` | 1 | `—` | `attribute` | **No** | Column PTDOW on BMDLYSCD |
| `PTEDTM` | 1 | `—` | `time` | **No** | Time in BMDLYSCD |
| `PTHSCD` | 1 | `—` | `tenant_key` | **No** | Hospital Code (Tenant Key) in BMDLYSCD |
| `PTRSCD` | 1 | `—` | `code` | **No** | Code / Identifier in BMDLYSCD |

### `TYSERCOD` — `patient_accounting` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `SEACTV` | 1 | `VARCHAR2` | `attribute` | Yes | Active flag |
| `SEHSCD` | 1 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |
| `SESECD` | 1 | `NUMBER` | `code` | **No** | Code / Identifier in TYSERCOD |
| `SESENA` | 1 | `VARCHAR2` | `name_ar` | Yes | Service code name (Arabic) |
| `SESENL` | 1 | `VARCHAR2` | `name_en` | Yes | Service code name (English) |

### `PMDRGCST` — `pharmacy_inventory` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DCBTN` | 1 | `VARCHAR2` | `attribute` | **No** | Column DCBTN on PMDRGCST |
| `DCCOST` | 1 | `NUMBER` | `amount` | **No** | Monetary Amount in PMDRGCST |
| `DCDRCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in PMDRGCST |

### `PMPMCSTK` — `pharmacy_inventory` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `PSBTN` | 1 | `VARCHAR2` | `attribute` | **No** | Column PSBTN on PMPMCSTK |
| `PSCUCT` | 1 | `NUMBER` | `attribute` | **No** | Column PSCUCT on PMPMCSTK |
| `PSDRCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in PMPMCSTK |
| `PSPHCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in PMPMCSTK |

### `PMSPLMST` — `pharmacy_inventory` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `SPSPCD` | 1 | `VARCHAR2` | `code` | **No** | Specialty code |
| `SPSPNA` | 1 | `VARCHAR2` | `name_ar` | **No** | Arabic name / description |
| `SPSPNL` | 1 | `VARCHAR2` | `name_en` | **No** | English name / description |

### `PMTRNTYP` — `pharmacy_inventory` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `TTHSCD` | 1 | `VARCHAR2` | `tenant_key` | **No** | Hospital / tenant code (hscd) |
| `TTTTDA` | 1 | `VARCHAR2` | `attribute` | **No** | Column TTTTDA on PMTRNTYP |
| `TTTTDL` | 1 | `VARCHAR2` | `attribute` | **No** | Column TTTTDL on PMTRNTYP |
| `TTTYPE` | 1 | `VARCHAR2` | `category` | **No** | Type / Category Code in PMTRNTYP |

### `PYDSGFRM` — `pharmacy_inventory` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `DFDFCD` | 1 | `VARCHAR2` | `code` | **No** | Code / Identifier in PYDSGFRM |
| `DFDFNA` | 1 | `VARCHAR2` | `name_ar` | **No** | Arabic name / description |
| `DFDFNL` | 1 | `VARCHAR2` | `name_en` | **No** | English name / description |

### `INV_TRN_REQUEST_ORDER_HEADER` — `pharmacy_inventory` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ADD_TRANSACTION_USER` | 1 | `—` | `audit_user` | **No** | User ID in INV_TRN_REQUEST_ORDER_HEADER |
| `REQUEST_EMPLOYEE_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_REQUEST_ORDER_HEADER |
| `REQUEST_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_REQUEST_ORDER_HEADER |

### `INV_TRN_TRANSACTION_HEADER` — `pharmacy_inventory` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `BRANCH_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_HEADER |
| `REQUEST_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_HEADER |
| `TRANSACTION_DOCUMENT_NUMBER` | 1 | `—` | `quantity` | **No** | Quantity / Count in INV_TRN_TRANSACTION_HEADER |
| `TRANSACTION_TIME` | 1 | `—` | `time` | **No** | Time in INV_TRN_TRANSACTION_HEADER |
| `WAREHOUSE_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in INV_TRN_TRANSACTION_HEADER |

### `V_INV_TRANSFER_ISSUED_DETAILS` — `pharmacy_inventory` (1 reports | MISSING from Seed | Cross-Schema (NOT in oracle_catalog.csv))

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ARABIC_NAME` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in V_INV_TRANSFER_ISSUED_DETAILS |
| `BRANCH_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in V_INV_TRANSFER_ISSUED_DETAILS |
| `EXPIRY_DATE` | 1 | `—` | `date` | **No** | Date in V_INV_TRANSFER_ISSUED_DETAILS |
| `ITEM_CODE` | 1 | `—` | `attribute` | **No** | Column ITEM_CODE on V_INV_TRANSFER_ISSUED_DETAILS |
| `ITEM_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in V_INV_TRANSFER_ISSUED_DETAILS |
| `LATIN_NAME` | 1 | `—` | `name_ar` | **No** | Arabic Name / Description in V_INV_TRANSFER_ISSUED_DETAILS |
| `LOT_CONTROL_NUMBER` | 1 | `—` | `quantity` | **No** | Ptbtn (Quantity / Count) |
| `LOT_EXPIRATION_DATE` | 1 | `—` | `date` | **No** | Date in V_INV_TRANSFER_ISSUED_DETAILS |
| `QTY` | 1 | `—` | `quantity` | **No** | Ptqty (Quantity) |
| `TRANSACTION_DOCUMENT_DATE` | 1 | `—` | `date` | **No** | Date in V_INV_TRANSFER_ISSUED_DETAILS |
| `TRANSACTION_DOCUMENT_NUMBER` | 1 | `—` | `quantity` | **No** | Quantity / Count in V_INV_TRANSFER_ISSUED_DETAILS |
| `WAREHOUSE_ID` | 1 | `—` | `identifier` | **No** | Unique Identifier in V_INV_TRANSFER_ISSUED_DETAILS |

### `OTOCURNC` — `pharmacy_inventory` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `OCORDN` | 1 | `NUMBER` | `attribute` | Yes | Order number (FK to OTORDERS.ORORDN) |

### `OTORDERS` — `pharmacy_inventory` (1 reports | In Seed | In Catalog)

| Column | Reports | Oracle Type | Semantic Role | Seed | Label / Data Returned |
|---|---:|---|---|---|---|
| `ORORDN` | 1 | `NUMBER` | `attribute` | Yes | Order number |

## 5. Canonical Production Join Graph (Top 40 Joins Across 57 Reports)

| Rank | Join Condition | Reports |
|---:|---|---:|
| 1 | `BMAPNBOK.ABCLCD = TYCLINIC.CLCLCD` | 10 |
| 2 | `AMDOCMST.DMDRN = BMAPNBOK.ABDRN` | 9 |
| 3 | `AMDOCMST.DMHSCD = BMAPNBOK.ABHSCD` | 8 |
| 4 | `BMAPNBOK.ABHSCD = TYCLINIC.CLHSCD` | 8 |
| 5 | `BMAPNBOK.ABNMBR = BMMORPRC.MPNMBR` | 8 |
| 6 | `BMAPNBOK.ABHSCD = BMMORPRC.MPHSCD` | 7 |
| 7 | `BMAPNBOK.ABHSCD = BMRSCMST.RMHSCD` | 7 |
| 8 | `BMAPNBOK.ABHSCD = TYHSPTAL.HSHSCD` | 7 |
| 9 | `BMAPNBOK.ABRSCD = BMRSCMST.RMRCCD` | 6 |
| 10 | `AHTRNHST.THFCCD = AMFINCAT.FCFCCD` | 5 |
| 11 | `AHTRNHST.THHSCD = AMFINCAT.FCHSCD` | 5 |
| 12 | `AHTRNHST.THHSCD = TYHSPTAL.HSHSCD` | 5 |
| 13 | `AMNRSSTN.NSHSCD = PARAMS.H` | 4 |
| 14 | `AMPATBIO_EXTEN.PBMEDN = BMAPNBOK.ABMEDN` | 4 |
| 15 | `BMAPNBOK.ABNMBR = BMAPNCMT.ACNMBR` | 3 |
| 16 | `AMPATBIO_EXTEN.PBNTCD = TYNATION.NANTCD` | 3 |
| 17 | `BMMORPRC.MPPRCD = TYPRCCOD.PCPCCD` | 3 |
| 18 | `AMCHARGE.CHHSCD = TYDEPART.DPHSCD` | 3 |
| 19 | `BMCLNPRC.CPCHIT = BMMORPRC.MPCHIT` | 3 |
| 20 | `BMCLNPRC.CPPRCD = BMMORPRC.MPPRCD` | 3 |
| 21 | `AMPATBIO.PBMEDN = BMAPNBOK.ABMEDN` | 3 |
| 22 | `AHTRNHST.THCHIT = AMCHARGE.CHCHIT` | 3 |
| 23 | `AHTRNHST.THHSCD = AMCHARGE.CHHSCD` | 3 |
| 24 | `AHTRNHST.THMEDN = AMPATBIO.PBMEDN` | 3 |
| 25 | `ACCOUNTS.CSHSCD = AJDADMIT.DAHSCD` | 2 |
| 26 | `ACCOUNTS.CSMEDN = AJDADMIT.DAMEDN` | 2 |
| 27 | `ACCOUNTS.PAACTN = AJDADMIT.DAACTN` | 2 |
| 28 | `AMPATACT.PACASN = CAPACITY.CSCASN` | 2 |
| 29 | `AMPATACT.PAHSCD = CAPACITY.CSHSCD` | 2 |
| 30 | `AMPATACT.PAMEDN = CAPACITY.CSMEDN` | 2 |
| 31 | `AMRABMST.RBBDCD = KEYS_.BED_CODE` | 2 |
| 32 | `AMRABMST.RBHSCD = PARAMS.H` | 2 |
| 33 | `AMRABMST.RBNSCD = KEYS_.STATION_CODE` | 2 |
| 34 | `AMRABMST.RBRMCD = KEYS_.ROOM_CODE` | 2 |
| 35 | `AMRABMST.STATION_CODE = KEYS_.STATION_CODE` | 2 |
| 36 | `CAPACITY.CSCASN = LAST_.CSCASN` | 2 |
| 37 | `CAPACITY.CSCASN = STATIONS.CSCASN` | 2 |
| 38 | `CAPACITY.CSHSCD = LAST_.CSHSCD` | 2 |
| 39 | `CAPACITY.CSHSCD = PARAMS.H` | 2 |
| 40 | `CAPACITY.CSHSCD = STATIONS.CSHSCD` | 2 |

## 6. High-Impact Recommendations to Upgrade the RAG System

Based on the exact gaps uncovered across these 57 production reports, here are the highest-leverage improvements ranked by expected accuracy gain:

### 1. Fix the Cross-Schema Oracle Catalog Blind Spot (`rag/oracle_catalog.py`)
- Currently `oracle_catalog.py` queries `USER_TAB_COLUMNS`, which misses all `FMIS.*` / `INV_*` / `DMS_*` / `ACR_*` tables used by 9 Pharmacy/Inventory reports.
- **Upgrade**: Add an optional `--catalog-schemas HMIS,FMIS` (or `ALL_TAB_COLUMNS` filtered to allowlisted schemas + accessible synonyms) so `oracle_catalog.csv` captures both `HMIS` and `FMIS`/`INV` tables with their `OWNER` column preserved.

### 2. Expand `hmis_seed_knowledge.json` Using This Ground-Truth Dictionary
- Add the **14 missing `HMIS` tables** (`DATE_FORMAT_MASK`, `RTOPRTRN`, `RYOPRPRC`, `RYOPRTYP`, `AMFACSTP`, `EVENTS`, `MMARCHIVE`, `TYACOMOD`, `TYADMITT`, `TYAGECOD`, `TYOCUPTN`, `TYTRNHOS`, `AMRABCNS`, `BMPLNTMP`), the **18 cross-schema Pharmacy/Inventory tables**, the **142 missing `HMIS` columns**, and the **top ~100 verified production joins**.
- Tag `RAG_PRIORITY=high` on the 63 core reporting tables (out of 3,292 total tables) so BM25 retrieval stops getting distracted by the other 3,200 rarely-queried staging/backup/internal tables.

### 3. Add a Production Report Exemplar Index (`rag/report_exemplars.json`) — Few-Shot SQL & Schema Grounding
- Right now RAG retrieves individual columns and tries to synthesize multi-table joins from scratch.
- **Upgrade**: Index all 57 verified reports as lightweight metadata exemplars (bilingual title, domain, tables, canonical joins, standard WHERE guards, and output fields — zero patient data). At query time, retrieve the top-2 most similar production exemplars to boost their tables/columns and supply proven multi-hop join paths and business filter guards (e.g., `THTYPE <> 'P'`, `THCNLD IS NULL`, `ABSTTS`, `APCNCL`).

### 4. Expand `rag/report_patterns.json` from 12 to ~25 Blueprints
- Add blueprints directly from the uncovered folders in `reports new version/`:
  - **Outpatient**: Appointment Day List, Cancelled/No-Show Appointments, Waiting Time / Walk-in vs Booked, Clinic Referral Status, Physician Schedule/Slot Utilization, Operating Room / Surgical Procedures (`RTOPRTRN` + `RYOPRPRC` + `BMMORPRC`).
  - **Pharmacy & Inventory**: Warehouse Stock Balance & Valuation, Drug Dispensing by Patient/Clinic, Near-Expiry & Expired Stock, Inter-Warehouse Transfer & Purchase Orders (`INV_TRN_TRANSACTION_WAREHOUSE` + `INV_STP_WAREHOUSE` + `INV_STP_ITEM_MASTER` + `DMS_STP_BRANCH`).
  - **Patient Accounting**: Cash vs Credit/Insurance Revenue, Unbilled/Open Accounts (`AMPATACT`), Doctor Commission/Share (`AHTRNHST.THDRAM`), Payer/Financial Category Summary (`AMFINCAT`).
  - **Inpatient Management**: Current Inpatients / Census (`AJDADMIT` + `AMNRSSTN`), Admissions & Discharges by Period, Length of Stay & Accommodation Class (`TYACOMOD` + `TYADMITT`).

### 5. Co-Occurrence-Weighted Join Path Planner (`rag/plan.py` & `authoring.py`)
- Many HMIS joins do not have formal Oracle `FOREIGN KEY` constraints in `USER_CONSTRAINTS` (only 138 FKs exist in `oracle_relationships.csv`, whereas these 57 reports use **212 distinct joins**).
- **Upgrade**: Merge the verified join graph extracted from these 57 reports into `hmis_seed_knowledge.json` with frequency weights so `plan_to_sql()` can run shortest-path join resolution between any two retrieved tables (e.g., `AHTRNHST` → `AMCHARGE` → `TYDEPART` or `BMAPNBOK` → `BMPHYSICALRES` → `TYCLINIC`).

### 6. Harvest Bilingual Column Headers into `rag/synonyms.json` & `GlossaryStore`
- The 57 JRXML files already contain hundreds of hospital-approved English ↔ Arabic column header pairs (`$P{lang}.equals("A") ? "..." : "..."`).
- **Upgrade**: Auto-extract those verified EN↔AR label pairs into `rag/synonyms.json` and default glossary terms so Arabic user prompts map directly to compact Oracle column codes (like `THDRAM`, `ABSTTS`, `APCNCL`, `DPDPCD`).

### 7. Build a 57-Report Ground-Truth RAG Evaluation Corpus (`examples/rag_eval_57_production.json`)
- Turn all 57 real reports into an automated hold-out evaluation benchmark wired into `scripts/ci_rag_quality.py` so every change to seed knowledge, synonyms, or retrieval weights is measured objectively on real HMIS table recall and column precision.
