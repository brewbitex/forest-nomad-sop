/* Pull the menu out of the built pages by running each page's own component,
   so what lands in the database is exactly what the site renders today. */
const fs = require('fs'), path = require('path'), vm = require('vm');
const SITE = path.resolve(__dirname, '../..');

function runComponent(html, file) {
  const m = html.match(/<script>\n([\s\S]*?)<\/script>/);
  if (!m) throw new Error(file + ': no runtime');
  const comp = m[1].match(/class Component extends DCLogic \{[\s\S]*?\n  \}\n\}/);
  if (!comp) throw new Error(file + ': no Component class');
  const ctx = { localStorage: { getItem: () => null, setItem: () => {} }, console };
  vm.createContext(ctx);
  vm.runInContext(
    'function DCLogic(){this.state=null}' +
    'DCLogic.prototype.setState=function(s){this.state=Object.assign({},this.state,s)};' +
    comp[0] +
    ';var __c=new Component();' +
    'if(__c.componentDidMount)__c.componentDidMount();' +
    'var __en=__c.renderVals();' +
    '__c.setState({hi:true});' +
    'var __hi=__c.renderVals();', ctx, { filename: file });
  return { en: ctx.__en, hi: ctx.__hi };
}

const COLOUR = { '#1F4FA6': 'blue', '#C01B2E': 'red', '#137A3C': 'green', '#E8B007': 'yellow' };

// the database holds plain text; HTML escaping belongs to the generator
function unesc(s) {
  return s.replace(/&#x27;|&#39;/g, "'").replace(/&quot;/g, '"')
          .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
}

const KITCHENS = [
  { slug: 'cafe',           page: 'Cafe.html' },
  { slug: 'indian-kitchen', page: 'IndianKitchen.html' },
  { slug: 'south-indian',   page: 'SouthIndian.html' },
  { slug: 'og-chats',       page: 'OGChats.html' },
];

const out = { kitchens: [], sops: {} };

KITCHENS.forEach((k, ki) => {
  const html = fs.readFileSync(path.join(SITE, k.page), 'utf8');
  const { en, hi } = runComponent(html, k.page);
  const tpl = html.slice(html.indexOf('<template id="tpl">'), html.indexOf('</template>'));

  const cols = (tpl.match(/<div class="col">/g) || []).length;
  const blocks = [...tpl.matchAll(
    /<div style="(--deep:(#[0-9A-Fa-f]{6})[^"]*)" data-icon="([^"]*)">\s*<h2 class="grp">\{\{ g(\d+) \}\}<\/h2>([\s\S]*?)<\/div>/g)];

  const groups = blocks.map(b => {
    const gi = parseInt(b[4], 10) - 1;
    const items = [...b[5].matchAll(/<a class="item" href="([^"]+)\.html">(.*?)<\/a>/g)]
      .map((it, i) => ({ slug: it[1], label_en: unesc(it[2]), position: i + 1 }));
    return {
      position: gi + 1,
      name_en: en.g ? en.g[gi] : en['g' + (gi + 1)],
      name_hi: hi.g ? hi.g[gi] : hi['g' + (gi + 1)],
      colour: COLOUR[b[2].toUpperCase()],
      icon: b[3],
      items,
    };
  }).sort((a, b) => a.position - b.position);

  out.kitchens.push({
    slug: k.slug, page: k.page, position: ki + 1, columns: cols,
    name_en: en.title, name_hi: hi.title, groups,
  });
});

for (const f of fs.readdirSync(SITE).filter(f => /^SOP_.*\.html$/.test(f))) {
  const html = fs.readFileSync(path.join(SITE, f), 'utf8');
  const { en, hi } = runComponent(html, f);
  const nums = Object.keys(en).filter(k => /^s\d+$/.test(k))
                     .sort((a, b) => +a.slice(1) - +b.slice(1));
  const title = unesc((html.match(/<h1>([\s\S]*?)<\/h1>/) || [])[1].trim());
  out.sops[f.replace(/\.html$/, '')] = {
    title_en: title,
    steps_en: nums.map(k => en[k]),
    steps_hi: nums.map(k => hi[k]),
  };
}

const nGroups = out.kitchens.reduce((n, k) => n + k.groups.length, 0);
const nDishes = out.kitchens.reduce((n, k) => n + k.groups.reduce((m, g) => m + g.items.length, 0), 0);
console.error(`kitchens ${out.kitchens.length}  groups ${nGroups}  dishes ${nDishes}  sops ${Object.keys(out.sops).length}`);

// every dish must have an SOP, and every SOP a dish
const slugs = new Set();
out.kitchens.forEach(k => k.groups.forEach(g => g.items.forEach(i => slugs.add(i.slug))));
const noSop = [...slugs].filter(s => !out.sops[s]);
const orphan = Object.keys(out.sops).filter(s => !slugs.has(s));
if (noSop.length) throw new Error('dishes with no SOP page: ' + noSop.join(', '));
if (orphan.length) throw new Error('SOP pages no dish links to: ' + orphan.join(', '));
out.kitchens.forEach(k => k.groups.forEach(g => {
  if (!g.colour) throw new Error(`${k.page} group ${g.position}: unmapped colour`);
  if (!g.name_en || !g.name_hi) throw new Error(`${k.page} group ${g.position}: missing name`);
}));
console.error('every dish has an SOP and every SOP has a dish');

fs.writeFileSync(path.join(__dirname, 'menu.json'), JSON.stringify(out, null, 1));
console.error('wrote menu.json');
