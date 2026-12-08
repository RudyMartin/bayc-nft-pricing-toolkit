"""Query dated BAYC sales, traits, wallet activity and listing snapshots."""
import argparse
import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path


def utc_day(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()


def connect(snapshot):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE trait(token TEXT, kind TEXT, label TEXT, PRIMARY KEY(token,kind));
        CREATE INDEX trait_label ON trait(kind,label,token);
        CREATE TABLE supply(kind TEXT,label TEXT,n INTEGER,PRIMARY KEY(kind,label));
        CREATE TABLE sale(id TEXT PRIMARY KEY,token TEXT,ts INTEGER,day TEXT,
                          tx TEXT,buyer TEXT,seller TEXT,eth REAL);
        CREATE INDEX sale_token_time ON sale(token,ts);
        CREATE INDEX sale_tx ON sale(tx,ts);
        CREATE TABLE listing(token TEXT,seller TEXT,eth REAL,observed_day TEXT);
        CREATE TABLE fx(day TEXT PRIMARY KEY, usd REAL);
        CREATE VIEW edges AS
            SELECT 'ape:'||token AS source,'has trait' AS relationship,
                   'trait:'||kind||':'||label AS target,NULL AS timestamp FROM trait
            UNION ALL SELECT 'ape:'||token,'sold in','sale:'||id,ts FROM sale
            UNION ALL SELECT 'sale:'||id,'settled in','tx:'||tx,ts FROM sale
            UNION ALL SELECT 'wallet:'||seller,'sold','sale:'||id,ts FROM sale
            UNION ALL SELECT 'sale:'||id,'bought by','wallet:'||buyer,ts FROM sale;
    """)
    db.executemany("INSERT INTO trait VALUES(?,?,?)", (
        (token, kind, label) for token, attrs in snapshot["traits"].items()
        for kind,label in attrs.items()))
    db.executemany("INSERT INTO supply VALUES(?,?,?)", (
        (kind,label,n) for kind, values in snapshot["trait_supply"].items()
        for label,n in values.items()))
    trades = {t["tradeId"]:t for t in snapshot["trades"]
              if t["unitPrice"] > 0 and not t["ohlcExcluded"]}
    db.executemany("INSERT INTO sale VALUES(?,?,?,?,?,?,?,?)", (
        (t["tradeId"],t["tokenId"],t["time"],utc_day(t["time"]),t["txHash"],
         t["buyer"],t["seller"],t["unitPrice"]) for t in trades.values()))
    db.executemany("INSERT INTO listing VALUES(?,?,?,?)", (
        (r["token"],r["seller"],r["price"],snapshot["as_of"])
        for r in snapshot["listings"] if r["status"]=="ACTIVE" and r["items"]==1))
    db.executemany("INSERT INTO fx VALUES(?,?)", snapshot["eth_usd"].items())
    return db


def token_sales(db, token, through, limit=10):
    return db.execute("""
        SELECT s.*, f.usd AS previous_close_usd, s.eth*f.usd AS approx_usd
        FROM sale s LEFT JOIN fx f ON f.day=date(s.day,'-1 day')
        WHERE s.token=? AND s.day<=? ORDER BY s.ts DESC,s.id LIMIT ?
    """, (token,through,limit)).fetchall()


def trait_comps(db, label, through, limit=8, token=None):
    return db.execute("""
        WITH ranked AS (
          SELECT s.*, row_number() OVER(PARTITION BY s.token ORDER BY s.ts DESC,s.id) AS rn
          FROM sale s WHERE s.day<=? AND (? IS NULL OR s.token<>?)
          AND EXISTS(SELECT 1 FROM trait t WHERE t.token=s.token AND t.label=? COLLATE NOCASE)
        )
        SELECT token,day,eth,tx FROM ranked WHERE rn=1 ORDER BY ts DESC,id LIMIT ?
    """, (through,token,token,label,limit)).fetchall()


def batch_resales(db, through, label=None, token=None, limit=20):
    return db.execute("""
        WITH eligible AS (SELECT * FROM sale WHERE day<=?),
        batches AS (SELECT tx FROM eligible GROUP BY tx HAVING count(DISTINCT token)>1),
        pairs AS (
            SELECT a.token,a.day AS bought_day,a.eth AS entry,a.tx AS entry_tx,
                   b.day AS sold_day,b.eth AS exit,b.tx AS exit_tx,
                   round((b.ts-a.ts)/86400.0,3) AS hold_days,
                   row_number() OVER(PARTITION BY a.id ORDER BY b.ts,b.id) AS rn
            FROM eligible a JOIN batches g ON g.tx=a.tx JOIN eligible b
              ON b.token=a.token AND b.seller=a.buyer AND b.ts>a.ts AND b.ts<=a.ts+604800
            WHERE (? IS NULL OR a.token=?)
            AND (? IS NULL OR EXISTS(SELECT 1 FROM trait t WHERE t.token=a.token AND t.label=? COLLATE NOCASE))
        )
        SELECT p.*, p.entry*f1.usd AS approx_entry_usd,p.exit*f2.usd AS approx_exit_usd
        FROM pairs p LEFT JOIN fx f1 ON f1.day=date(p.bought_day,'-1 day')
        LEFT JOIN fx f2 ON f2.day=date(p.sold_day,'-1 day')
        WHERE rn=1 ORDER BY bought_day DESC,token LIMIT ?
    """, (through,token,token,label,label,limit)).fetchall()


def render_token(db, token, through):
    if not token.isdecimal():
        raise ValueError("Expected a numeric token ID")
    lines=["flowchart TD",f'    A["BAYC #{token}"]']
    traits=db.execute("SELECT kind,label FROM trait WHERE token=? ORDER BY kind",(token,)).fetchall()
    if not traits:
        raise ValueError("No metadata for that token in the snapshot")
    labels = [f"{t['kind']} · {t['label']}".replace('"',"&quot;") for t in traits]
    lines.append(f'    A --> T["{" / ".join(labels)}"]')
    last="A"
    for i,sale in enumerate(reversed(token_sales(db,token,through,8))):
        node=f"S{i}"
        stamp=datetime.fromtimestamp(sale["ts"], timezone.utc).strftime("%b %d %H:%M UTC")
        batch_size=db.execute("SELECT count(DISTINCT token) FROM sale WHERE tx=? AND day<=?",
                              (sale["tx"],through)).fetchone()[0]
        batch=f" · {batch_size}-ape batch" if batch_size>1 else ""
        lines.append(f'    {last} --> {node}["{stamp} · {sale["eth"]:.3f} ETH{batch}"]')
        last=node
    return "\n".join(lines)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("--through",type=date.fromisoformat)
    sub=p.add_subparsers(dest="command",required=True)
    g=sub.add_parser("graph");g.add_argument("token")
    c=sub.add_parser("comps");c.add_argument("trait")
    b=sub.add_parser("resales");b.add_argument("--trait")
    args=p.parse_args()
    data=json.loads(args.snapshot.read_text())
    through=min(args.through.isoformat(),data["as_of"]) if args.through else data["as_of"]
    db=connect(data)
    if args.command=="graph":
        print(render_token(db,args.token,through))
    else:
        result=trait_comps(db,args.trait,through) if args.command=="comps" else batch_resales(db,through,args.trait)
        print(json.dumps([dict(row) for row in result],indent=2))


if __name__=="__main__":
    main()
