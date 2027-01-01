"""Focused synthetic trip-sheet checks. Run with python tools/test_print_scope.py."""
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    bundle = (Path(__file__).resolve().parents[1] / "web/app.js").read_text(encoding="utf-8")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(service_workers="block")
        page.route("**/*", lambda route: route.abort())
        page.set_content("""
          <div id="planOut"><button id="planShare"></button>
          <button id="planPrint" aria-describedby="planShareHint">Print</button>
          <p id="planShareHint"></p>
          <div data-row="about"><h3>Sources</h3><p></p></div></div>
        """)
        checks = page.evaluate(r"""bundle => {
          // Use the shipped paper builder and canvas renderer, with no network or stored plans.
          const $ = s => document.querySelector(s);
          let checked = true;
          const lastPlan = {dayStr:'2026-12-31',port:{n:'Sample Harbor',lat:33,lon:-118},
            pick:'Sample',advs:[],spots:[],fresh:{},harborWx:{sum:'Sample wind'}};
          const ctx = { $, lastPlan, planStatus:null, CFG:{printChart:true}, S:{hide:false},
            CH:null, refreshPlanWarnings:()=>{}, shareEditMessage:()=>null, planNotice:()=>[],
            departureChosen:()=>true, departurePort:()=>lastPlan.port, shareAdvisories:()=>[],
            planWarningsChecked:()=>checked, advTxt:a=>a.event, warningGroups:a=>a.length?[['Warning',a]]:[], strongerFirst:()=>0,
            fmtStamp:{format:()=> 'Wed, Dec 30, 10:05 AM'}, fmtClock:{format:()=> '8:05 PM'},
            alertsAt:Date.now()-36000000, fcTime:t=>t||0 };
          // Complete declarations only. The compact build has no line breaks.
          for (const name of ['paperMap','planPaper','tripSheet','updatePlanShare']) {
            const start=bundle.indexOf('function '+name+'(');
            if (start<0) throw Error(name);
            for(let j=bundle.indexOf('}',start);j>=0 && j-start<16000;j=bundle.indexOf('}',j+1)) {
              try {
                ctx[name]=Function(...Object.keys(ctx),'return ('+bundle.slice(start,j+1)+')')(...Object.values(ctx));
                break;
              } catch(e) { if (!(e instanceof SyntaxError)) throw e; }
            }
            if (!ctx[name]) throw Error('Missing '+name);
          }
          const scope='This chart does not predict trip-day water temperatures.';
          const lead='lead 8 h 15 min';
          const source=$('[data-row=about] p');
          source.textContent='Water temperatures are from Dec 30. '+scope+' Surface forecast · '+lead+'.';
          const sheet=()=>ctx.tripSheet(ctx.planPaper()).getAttribute('aria-label').replace(/\s+/g,' ');
          const normal=sheet();
          lastPlan.advs=[{event:'Gale Warning',when:'Tomorrow',covers:true,zones:[],what:'Sample'}];
          const gale=sheet();
          lastPlan.advs=[];
          source.textContent='Water temperatures are from Dec 30. Surface forecast · lead 8 h.';
          checked=false;
          const missing=sheet();
          lastPlan.hasMark=true;
          lastPlan.spots=[{mine:true,n:'Hidden Example'}];
          ctx.updatePlanShare();
          const desc=$('#planPrint').getAttribute('aria-describedby');
          const hint=desc && document.getElementById(desc)?.textContent;
          return {
            checked:normal.includes('10:05 AM PT. Check NWS before leaving.') && normal.includes('8:05 PM PT'),
            gale:gale.includes('Gale Warning') && gale.includes('Last complete check Wed, Dec 30, 10:05 AM PT. Check NWS before leaving.'),
            unknown:missing.includes('Marine warnings not checked.') && !missing.includes('Marine warnings checked'),
            scope:normal.includes(scope) && !missing.includes(scope),
            lead:normal.includes(lead) && missing.includes('lead 8 h.'),
            hint:!!hint && hint.includes('Saved spots and trip details are hidden') &&
              !hint.includes('public places') && $('#planShareHint').textContent.includes('public places'),
            privacy:!sheet().includes('Hidden Example')
          };
        }""", bundle)
        from playwright.sync_api import expect
        expect(page.locator("#planPrint")).to_have_accessible_description(
            "Saved spots and trip details are hidden. Check all area rules.", timeout=1000)
        browser.close()
    print(checks)
    assert all(checks.values()), [name for name, ok in checks.items() if not ok]


if __name__ == "__main__":
    main()
