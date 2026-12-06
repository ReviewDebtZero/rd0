import os
import pyarrow.parquet as pq, pandas as pd
f=pq.ParquetFile(os.environ.get('AIDEV_DATA','data/')+'pr_commit_details.parquet'); parts=[]
for i in range(f.num_row_groups):
    t=f.read_row_group(i,columns=['pr_id','filename']).to_pandas().drop_duplicates(); parts.append(t)
d=pd.concat(parts).drop_duplicates(); d.to_parquet(os.environ.get('WORK','work/')+'pr_files.parquet'); print(len(d), d.pr_id.nunique())
