"""Refresh linked public sources locally; use --interval for a foreground watcher."""
import argparse,json,time
from pathlib import Path
from eligibility import Discovery
from opportunityhub import Tracker
from subscriptions import Subscriptions
from alerts import alerts

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='data/opportunities.db');p.add_argument('--interval',type=int,default=0,help='Seconds between refreshes; 0 means once');a=p.parse_args()
    if a.interval and a.interval<300:p.error('interval must be at least 300 seconds')
    Path(a.db).parent.mkdir(parents=True,exist_ok=True)
    d=Discovery(Tracker(a.db))
    try:
        while True:
            r=Subscriptions(d).scan();notices=alerts(d)
            print(json.dumps({'refresh':r,'new':len(notices['new']),'due':len(notices['due'])}),flush=True)
            if not a.interval:break
            time.sleep(a.interval)
    except KeyboardInterrupt:pass
if __name__=='__main__':main()
