# Production JRXML Live Oracle Verification Report

- **Total reports checked:** 57
- **Passed (live Oracle -> JasperReports 5.6.0 PDF):** 50
- **Failed:** 7
- **Skipped (no SQL query):** 0
- **Total elapsed:** 558.0s

## Failure Categories

| Category | Count |
|---|---:|
| `missing_subreport_or_resource` | 5 |
| `timeout` | 2 |

## Per-Report Results

| Report | Status | Mode | Pages | Time (ms) | Category / Error |
|---|---|---|---:|---:|---|
| `reports new version\Bed_Occupancy_Grouped.jrxml` | **PASS** | jdbc | 1 | 5367 | OK |
| `reports new version\chem_clnc_j.jrxml` | **FAIL** | jdbc | 0 | 4673 | `missing_subreport_or_resource`: preview generation failed: Exception in thread "main" net.sf.jasperreports.engine.JRException: Resource not found at : C:\Users\Yousef Karam |
| `reports new version\clinic_book_j.jrxml` | **PASS** | jdbc | 1 | 4826 | OK |
| `reports new version\disfrm_j.jrxml` | **FAIL** | jdbc | 0 | 4760 | `missing_subreport_or_resource`: database operation failed: 26/12/25 16:47:15 WARN component.ComponentsEnvironment: Found two components for namespace http://jasperreports.s |
| `reports new version\fin_crdt_lst_nat_j.jrxml` | **PASS** | jdbc | 1 | 6096 | OK |
| `reports new version\hmis_rag_report_j.jrxml` | **FAIL** | jdbc | 0 | 2129 | `missing_subreport_or_resource`: preview generation failed: Exception in thread "main" net.sf.jasperreports.engine.JRException: Errors were encountered when compiling report |
| `reports new version\inpatient management\ADM_FRM_j.jrxml` | **PASS** | jdbc | 5 | 6563 | OK |
| `reports new version\inpatient management\Bed_Occupancy_Grouped.jrxml` | **PASS** | jdbc | 1 | 4702 | OK |
| `reports new version\inpatient management\disfrm_j.jrxml` | **FAIL** | jdbc | 0 | 4644 | `missing_subreport_or_resource`: database operation failed: 26/12/25 16:47:40 WARN component.ComponentsEnvironment: Found two components for namespace http://jasperreports.s |
| `reports new version\inpatient management\Monthly_Bed_Occupancy.jrxml` | **FAIL** | jdbc | 0 | 120165 | `timeout`: preview timed out |
| `reports new version\Monthly_Bed_Occupancy.jrxml` | **FAIL** | jdbc | 0 | 121034 | `timeout`: preview timed out |
| `reports new version\Monthly_Pharmacy_Sales.jrxml` | **PASS** | jdbc | 1 | 5464 | OK |
| `reports new version\outpat_appn_sts_sum_j.jrxml` | **PASS** | jdbc | 1 | 6171 | OK |
| `reports new version\outpat_inpat_bio_j.jrxml` | **PASS** | jdbc | 1 | 4566 | OK |
| `reports new version\outpat_prc_lst_j.jrxml` | **PASS** | jdbc | 1 | 4653 | OK |
| `reports new version\outpat_ptrack_j.jrxml` | **PASS** | jdbc | 1 | 5143 | OK |
| `reports new version\outpat_revnu_j.jrxml` | **PASS** | jdbc | 1 | 4856 | OK |
| `reports new version\outpat_revnu_o_j.jrxml` | **PASS** | jdbc | 1 | 5674 | OK |
| `reports new version\outpatient\chem_clnc_j.jrxml` | **PASS** | jdbc | 1 | 4737 | OK |
| `reports new version\outpatient\clinic_book_j.jrxml` | **PASS** | jdbc | 1 | 4924 | OK |
| `reports new version\outpatient\outpat_apnt_res_rep_j.jrxml` | **PASS** | jdbc | 1 | 10260 | OK |
| `reports new version\outpatient\outpat_apnt_stat_sum_j.jrxml` | **PASS** | jdbc | 1 | 7566 | OK |
| `reports new version\outpatient\outpat_app_day_j.jrxml` | **PASS** | jdbc | 1 | 5772 | OK |
| `reports new version\outpatient\outpat_appn_sts_sum_j.jrxml` | **PASS** | jdbc | 1 | 5059 | OK |
| `reports new version\outpatient\outpat_canc_bills_j.jrxml` | **PASS** | jdbc | 1 | 4244 | OK |
| `reports new version\outpatient\outpat_clnc_lst_det_sts_j.jrxml` | **PASS** | jdbc | 1 | 5660 | OK |
| `reports new version\outpatient\outpat_daily_apnt_j.jrxml` | **PASS** | jdbc | 1 | 4734 | OK |
| `reports new version\outpatient\outpat_dly_stat_clnc_j.jrxml` | **PASS** | jdbc | 1 | 4598 | OK |
| `reports new version\outpatient\outpat_doctr_appnt_j.jrxml` | **PASS** | jdbc | 1 | 4801 | OK |
| `reports new version\outpatient\outpat_fut_appn_j.jrxml` | **PASS** | jdbc | 1 | 4267 | OK |
| `reports new version\outpatient\outpat_inpat_bio_j.jrxml` | **PASS** | jdbc | 1 | 5152 | OK |
| `reports new version\outpatient\outpat_prc_lst_j.jrxml` | **PASS** | jdbc | 1 | 4954 | OK |
| `reports new version\outpatient\outpat_ref_appn_sts_j.jrxml` | **PASS** | jdbc | 1 | 8307 | OK |
| `reports new version\outpatient\outpat_revnu_j.jrxml` | **PASS** | jdbc | 1 | 4651 | OK |
| `reports new version\outpatient\outpat_sum_clnc_stat_j.jrxml` | **PASS** | jdbc | 2 | 9696 | OK |
| `reports new version\outpatient\outpat_tot_chg_clnc_dtl_j.jrxml` | **PASS** | jdbc | 2 | 8953 | OK |
| `reports new version\outpatient\outpat_tot_chg_clnc_sum_j.jrxml` | **PASS** | jdbc | 2 | 7607 | OK |
| `reports new version\outpatient\outpat_wk_act_doc_pat_j.jrxml` | **PASS** | jdbc | 1 | 5191 | OK |
| `reports new version\patient accounting\fin_crdt_lst_nat_j.jrxml` | **PASS** | jdbc | 1 | 7019 | OK |
| `reports new version\patient accounting\fin_doc_inc_srv_j.jrxml` | **PASS** | jdbc | 1 | 9995 | OK |
| `reports new version\patient accounting\fin_doc_inc_sts_j.jrxml` | **PASS** | jdbc | 1 | 4688 | OK |
| `reports new version\patient accounting\fin_pat_wthout_fb_j.jrxml` | **PASS** | jdbc | 2 | 6403 | OK |
| `reports new version\patient accounting\fin_rev_dep_j.jrxml` | **PASS** | jdbc | 1 | 4935 | OK |
| `reports new version\patient accounting\fin_tmp_srv_j.jrxml` | **PASS** | jdbc | 1 | 8940 | OK |
| `reports new version\patient accounting\reset_depositep_j.jrxml` | **PASS** | jdbc | 1 | 5318 | OK |
| `reports new version\pharmacy\PCY_ADDITION_PHARMACY.jrxml` | **PASS** | jdbc | 1 | 8476 | OK |
| `reports new version\pharmacy\pcy_char_disp.jrxml` | **PASS** | jdbc | 1 | 5726 | OK |
| `reports new version\pharmacy\pcy_drg_loc_j.jrxml` | **PASS** | jdbc | 1 | 4672 | OK |
| `reports new version\pharmacy\pcy_drg_trnsf_dptk_j.jrxml` | **PASS** | jdbc | 2 | 8649 | OK |
| `reports new version\pharmacy\pcy_dsp_drg_j.jrxml` | **PASS** | jdbc | 1 | 4669 | OK |
| `reports new version\pharmacy\pcy_dubarc_j.jrxml` | **PASS** | jdbc | 1 | 4174 | OK |
| `reports new version\pharmacy\pcy_expry_drg_j.jrxml` | **PASS** | jdbc | 1 | 4767 | OK |
| `reports new version\pharmacy\pcy_near_expr_j.jrxml` | **PASS** | jdbc | 1 | 6005 | OK |
| `reports new version\pharmacy\pcy_ret_drug_j.jrxml` | **PASS** | jdbc | 1 | 5774 | OK |
| `reports new version\regest_j.jrxml` | **PASS** | jdbc | 5 | 5165 | OK |
| `reports new version\reset_depositep_j.jrxml` | **FAIL** | jdbc | 0 | 4670 | `missing_subreport_or_resource`: preview generation failed: Exception in thread "main" net.sf.jasperreports.engine.JRException: Resource not found at : C:\Users\Yousef Karam |
| `reports new version\reset_depositep_j_ge.jrxml` | **PASS** | jdbc | 1 | 5294 | OK |
