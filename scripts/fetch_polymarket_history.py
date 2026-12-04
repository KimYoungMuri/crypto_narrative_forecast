"""python scripts/fetch_polymarket_history.py /path/to/polymarket_onchain/

Daily prices of Polymarket markets that name a pilot narrative, from the public on-chain dataset
SII-WANGZJ/Polymarket_data (MIT, fills from 2022-11-21 to 2026-10-04). Needs markets.parquet and
orderfilled.parquet (127 GB) on disk; the fills are in time order, so only the 2024 row groups are read.
Writes markets.csv and daily.csv in the current folder. Copy them to data/processed/polymarket/.

Amounts are uint256 little-endian, in millionths. A match emits one event per filled maker order plus one
summary event whose taker is the exchange contract; the summary rows are dropped so volume is not doubled.
Price = USDC paid / outcome shares. Rows that swap two outcome tokens are skipped.
"""
import collections, csv, datetime as dt, sys
import duckdb
D=sys.argv[1].rstrip("/")+"/"
c=duckdb.connect(); c.execute("SET threads=2"); c.execute("SET memory_limit='3GB'")
pat=r"(?i)eigen|restak|ether\.?fi|renzo|pendle|ai16z|virtuals|ai agent|\$goat|fartcoin|truth terminal|aixbt"
spans=[("2024-01-01","2024-05-05"),("2024-09-01","2025-01-05")]
mk=c.sql(f"""SELECT id,question,token1,token2,answer1,answer2,volume,created_at,end_date FROM '{D}markets.parquet'
 WHERE regexp_matches(question||' '||coalesce(event_title,''),'{pat}') AND question NOT ILIKE '%Gävle%'
 AND ((created_at<=TIMESTAMP '2024-05-05' AND end_date>=TIMESTAMP '2024-01-01') OR (created_at<=TIMESTAMP '2025-01-05' AND end_date>=TIMESTAMP '2024-09-01'))""").fetchall()
tok={}
for r in mk: tok[r[2]]=(r[0],r[1],r[4]); tok[r[3]]=(r[0],r[1],r[5])
print(len(mk),"markets")
with open("markets.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["id","question","token1","token2","answer1","answer2","volume","created_at","end_date"]); w.writerows(mk)
c.execute("CREATE TABLE t(id VARCHAR)"); c.executemany("INSERT INTO t VALUES (?)",[[k] for k in tok])
where=" OR ".join(f"(timestamp BETWEEN epoch(TIMESTAMP '{a}') AND epoch(TIMESTAMP '{b}'))" for a,b in spans)
rows=c.sql(f"""SELECT timestamp,maker_asset_id,taker_asset_id,maker_amount_filled,taker_amount_filled FROM '{D}orderfilled.parquet'
 WHERE ({where}) AND lower(taker)<>lower(contract) AND (maker_asset_id IN (SELECT id FROM t) OR taker_asset_id IN (SELECT id FROM t))""").fetchall()
print(len(rows),"fills")
day=collections.defaultdict(lambda:[0.0,0.0,0,None])  # usdc, shares, n, last price
for ts,ma,ta,mf,tf in sorted(rows):
    m=int.from_bytes(mf,"little"); t=int.from_bytes(tf,"little")
    if not m or not t: continue
    if ma=="0": token,usdc,sh=ta,m,t
    elif ta=="0": token,usdc,sh=ma,t,m
    else: continue
    p=usdc/sh
    if not 0<p<=1: continue
    k=(dt.datetime.fromtimestamp(ts,dt.timezone.utc).date().isoformat(),token)
    d=day[k]; d[0]+=usdc/1e6; d[1]+=sh/1e6; d[2]+=1; d[3]=p
with open("daily.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["day","market_id","question","outcome","token","vwap","close","usdc_volume","fills"])
    for (d,token),v in sorted(day.items()):
        mid,q,ans=tok[token]; w.writerow([d,mid,q,ans,token,round(v[0]/v[1],4),round(v[3],4),round(v[0],2),v[2]])
print("done", len(day), "market-days")
