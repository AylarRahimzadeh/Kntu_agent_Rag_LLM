# P1 metadata dry-run summary

| doc_id | changed_fields | before | after | warnings |
|---|---|---|---|---|
| `all-regulation-001` | approval_date | `{"approval_date": "1402/04/25"}` | `{"approval_date": "1402/07/01"}` | [] |
| `all-regulation_amendment-001` | approval_date, amendment_date | `{"approval_date": "1393/9/4", "amendment_date": "-"}` | `{"approval_date": "1393/09/04", "amendment_date": "1393/09/04"}` | [] |
| `bachelor-master-regulation-001` | approval_date | `{"approval_date": "1393/05/05"}` | `{"approval_date": "1393/04/25"}` | [] |
| `bachelor-regulation-003` | effective_date | `{"effective_date": "-"}` | `{"effective_date": "1402/06/01"}` | [] |
| `bachelor-regulation_amendment-001` | status, approval_date, amendment_date | `{"status": "current", "approval_date": "1393/9/4", "amendment_date": "-"}` | `{"status": "archived", "approval_date": "1393/09/04", "amendment_date": "1393/09/04"}` | [] |
| `doctorate-regulation-001` | approval_date | `{"approval_date": "1397/03/01"}` | `{"approval_date": "1398/03/21"}` | [] |
| `doctorate-regulation_amendment-001` | approval_date, amendment_date, effective_date | `{"approval_date": "1393/11/21", "amendment_date": "-", "effective_date": "-"}` | `{"approval_date": "1394/02/01", "amendment_date": "1394/02/01", "effective_date": "1394/02/01"}` | [] |
| `doctorate-form-003` | approval_date | `{"approval_date": "1394/06/63"}` | `{"approval_date": "1394/06/11"}` | [] |
| `doctorate-form-004` | approval_date | `{"approval_date": "1388/03/63"}` | `{"approval_date": "1388/03/09"}` | [] |

## Manifest header diff

```diff
@@ -1,184 +1,184 @@
-doc_id,source_path,md_path,sha256,ext,bytes,pages,degree,degree_all,doc_type,audience,track,title,year,article_count,note_count,content_mode,status,approving_body,duplicate_of,flags,approval_date,effective_date,valid_until,effective_note,validity_note,keywords,topic,amends,supersedes,superseded_by
+doc_id,source_path,md_path,sha256,ext,bytes,pages,degree,degree_all,doc_type,audience,track,title,year,article_count,note_count,content_mode,status,approving_body,duplicate_of,flags,approval_date,effective_date,valid_until,effective_note,validity_note,keywords,topic,amends,supersedes,superseded_by,amendment_date,parent_doc_id
```
