// Gear Finder ranking: which items rank #1, #2, #3... for a spec, level and faction.
// Shared by the Gear Finder page (site/gear/index.html) and the addon data generator (tools/gen_addon_data.mjs),
// so the in-game rankings are the site's rankings. Items are data.json rows (compact arrays), read by field name:
// it[F.equip]. F is the 'gear' layout of tools/data/item_fields.json (checked by tools/item_fields_check.mjs).
// speed is present only on weapons that have one; other rows end at needs.
(function(root){
  'use strict';
  const F={name:0,equip:1,type:2,ilvl:3,req:4,source:5,statsText:6,quality:7,faction:8,mask:9,id:10,stats:11,profession:12,flags:13,needs:14,speed:15};
  const CLASS_BIT={Warrior:1,Paladin:2,Hunter:4,Rogue:8,Priest:16,Shaman:32,Mage:64,Warlock:128,Druid:256};
  // ---- what each class can use (Classic proficiencies) ----
  // The class and spec tables below are copies of tools/data/classes.json, checked by tools/classes_check.mjs.
  const MELEE={
    Warrior:{oneHand:['Axe','Mace','Sword','Dagger','Fist Weapon','Miscellaneous'],twoHand:['Axe','Mace','Sword','Polearm','Staff']},
    Paladin:{oneHand:['Axe','Mace','Sword','Miscellaneous'],twoHand:['Axe','Mace','Sword','Polearm']},
    Hunter:{oneHand:['Axe','Sword','Dagger','Fist Weapon','Miscellaneous'],twoHand:['Axe','Sword','Polearm','Staff']},
    Rogue:{oneHand:['Sword','Mace','Dagger','Fist Weapon','Miscellaneous'],twoHand:[]},
    Priest:{oneHand:['Mace','Dagger','Miscellaneous'],twoHand:['Staff']},
    Shaman:{oneHand:['Axe','Mace','Dagger','Fist Weapon','Miscellaneous'],twoHand:['Axe','Mace','Staff']},
    Mage:{oneHand:['Sword','Dagger','Miscellaneous'],twoHand:['Staff']},
    Warlock:{oneHand:['Sword','Dagger','Miscellaneous'],twoHand:['Staff']},
    Druid:{oneHand:['Mace','Dagger','Fist Weapon','Miscellaneous'],twoHand:['Mace','Staff']}
  };
  const RANGED_OK={Warrior:['Bow','Gun','Crossbow','Thrown'],Hunter:['Bow','Gun','Crossbow','Thrown'],Rogue:['Bow','Gun','Crossbow','Thrown'],Priest:['Wand'],Mage:['Wand'],Warlock:['Wand']};
  const RELIC={Paladin:'Libram',Shaman:'Totem',Druid:'Idol'};
  const SHIELD=new Set(['Warrior','Paladin','Shaman']);
  const DUAL=new Set(['Warrior','Rogue','Hunter']);
  // specs that fight with two one-handers: their #1 and #2 weapons are worn together and the Off Hand row is not used
  const DUAL_SPECS=new Set(['fury-warrior','combat-rogue','assassination-rogue','subtlety-rogue']);
  // specs built around a two-handed weapon: never an off-hand
  const TWOHAND_SPECS=new Set(['arms-warrior','retribution-paladin','enhancement-shaman','feral-dps-druid','feral-tank-druid']);
  // Hunters: their melee weapon is mostly a stat stick, so compare a two-hander with a pair of one-handers
  const PAIR_OR_2H=new Set(['Hunter']);
  // the armor types each class wears, best first; a slot falls back to the next type only if it has nothing of the better one.
  // Healers are the exception (owner's decision, Dec 5, 2026): they wear whatever scores best among these types,
  // unless the page's "keep my best armor type" box is ticked (keepArmor).
  const ARMOR={
    Warrior:{below40:['Mail','Leather','Cloth'],from40:['Plate','Mail','Leather','Cloth']},
    Paladin:{below40:['Mail','Leather','Cloth'],from40:['Plate','Mail','Leather','Cloth']},
    Hunter:{below40:['Leather','Cloth'],from40:['Mail','Leather','Cloth']},
    Rogue:{below40:['Leather','Cloth'],from40:['Leather','Cloth']},
    Priest:{below40:['Cloth'],from40:['Cloth']},
    Shaman:{below40:['Leather','Cloth'],from40:['Mail','Leather','Cloth']},
    Mage:{below40:['Cloth'],from40:['Cloth']},
    Warlock:{below40:['Cloth'],from40:['Cloth']},
    Druid:{below40:['Leather','Cloth'],from40:['Leather','Cloth']}
  };
  function armorTiers(cls,L){ const a=ARMOR[cls]; return (L>=40?a.from40:a.below40).slice(); }
  // only Leather, Mail and Plate are limited; anything else (no type, Cloth, Miscellaneous) everyone can wear
  function armorOK(cls,type,L){ return !['Leather','Mail','Plate'].includes(type) || armorTiers(cls,L).includes(type); }
  // true when the spec may mix armor types (healers, unless keepArmor)
  function freeArmor(S,keepArmor){ return S.role==='heal' && !keepArmor; }
  const ARMOR_ROWS=new Set(['Head','Shoulder','Chest','Wrist','Hands','Waist','Legs','Feet']);
  // which finder row an item can fill
  function rowsFor(it,S,L){
    const slot=it[F.equip], type=it[F.type], cls=S.cls;
    const tankNo2H = S.role==='tank' && cls!=='Druid';
    switch(slot){
      case 'Head':case 'Shoulder':case 'Chest':case 'Wrist':case 'Hands':case 'Waist':case 'Legs':case 'Feet':
        return armorOK(cls,type,L)?[slot]:[];
      case 'Neck':case 'Back': return [slot];
      case 'Finger': return ['Rings'];
      case 'Trinket': return ['Trinkets'];
      case 'Main Hand': return MELEE[cls].oneHand.includes(type)?['Weapon']:[];
      case 'One-Hand': { if(!MELEE[cls].oneHand.includes(type)) return []; return DUAL.has(cls)?['Weapon','Off Hand']:['Weapon']; }
      case 'Two-Hand': return (!tankNo2H && MELEE[cls].twoHand.includes(type))?['Weapon']:[];
      case 'Off Hand (Weapon)': return DUAL.has(cls)&&MELEE[cls].oneHand.includes(type)?['Off Hand']:[];
      case 'Off Hand (Shield)': return SHIELD.has(cls)?['Off Hand']:[];
      case 'Held In Off-hand': return ['Off Hand'];
      case 'Ranged': case 'Thrown': return (RANGED_OK[cls]||[]).includes(type)?['Ranged']:[];
      case 'Relic': return RELIC[cls]===type?['Ranged']:[];
    }
    return [];
  }
  const ROWS=['Head','Neck','Shoulder','Back','Chest','Wrist','Hands','Waist','Legs','Feet','Rings','Trinkets','Weapon','Off Hand','Ranged'];

  function weightsAt(S,L){
    const ks=Object.keys(S.wl).map(Number).sort((a,b)=>a-b);
    if(L<=ks[0]) return S.wl[ks[0]]; if(L>=ks[ks.length-1]) return S.wl[ks[ks.length-1]];
    let a=ks[0],b=ks[1]; for(let j=0;j<ks.length-1;j++){ if(L>=ks[j]&&L<=ks[j+1]){a=ks[j];b=ks[j+1];break;} }
    const t=(L-a)/(b-a), wa=S.wl[a], wb=S.wl[b], out={};
    new Set([...Object.keys(wa),...Object.keys(wb)]).forEach(k=>{out[k]=Math.round(((wa[k]||0)+t*((wb[k]||0)-(wa[k]||0)))*100)/100;});
    return out;
  }
  // ---- capped stats (hit, expertise): a weight below the cap (W[k]), one above it (W[k+'_over']) and the cap ----
  // The cap is the gear's hit (expertise) past which the spec gains nothing against an elite of its level; it is the
  // stored level's at or below L, never interpolated (a talent point is all-or-nothing). An item's capped stat counts at
  // the below-cap weight up to its row's room, the rest at the above-cap weight: room = cap - (the published set's
  // total - that row's stored item), with the set's and the rows' amounts (S.capset) interpolated like the weights.
  const r2=x=>Math.round(x*100)/100;
  function capAt(S,L){
    if(!S.cap) return {};
    const ks=Object.keys(S.cap).map(Number).sort((a,b)=>a-b);
    let a=ks[0]; for(const k of ks) if(k<=L) a=k;
    return S.cap[a]||{};
  }
  function roomAt(S,L){
    const cap=capAt(S,L), ks=Object.keys(cap), out={};
    if(!ks.length||!S.capset) return out;
    const lv=Object.keys(S.capset).map(Number).sort((a,b)=>a-b);
    const amt=get=>{
      if(L<=lv[0]) return get(S.capset[lv[0]]); if(L>=lv[lv.length-1]) return get(S.capset[lv[lv.length-1]]);
      let a=lv[0],b=lv[1]; for(let j=0;j<lv.length-1;j++){ if(L>=lv[j]&&L<=lv[j+1]){a=lv[j];b=lv[j+1];break;} }
      const t=(L-a)/(b-a), va=get(S.capset[a]), vb=get(S.capset[b]);
      return r2(va+t*(vb-va));
    };
    for(const r of ROWS){
      const o={};
      for(const k of ks){
        const set=amt(c=>(c.set||{})[k]||0), row=amt(c=>((c.rows||{})[r]||{})[k]||0);
        o[k]=r2(cap[k]-(set-row));
      }
      out[r]=o;
    }
    return out;
  }
  // the rows where two items are worn, and each unique-equipped item's group (data.json 'unique': {group: [item ids]}),
  // as {item id: group}. A character can wear only one item of a group.
  const PAIR_ROWS=['Rings','Trinkets'];
  function uniqueOf(D){
    const m={};
    for(const [g,ids] of Object.entries(D.unique||{})) for(const id of ids) m[id]=g;
    return m;
  }
  // an item's score in one row: its stats times the weights; room: that row's room per capped stat (none: plain weights)
  function score(it,W,room){
    const st=it[F.stats]; let s=0;
    for(const k in st){
      const v=st[k];
      if(room&&room[k]!==undefined){ const b=Math.max(0,Math.min(v,room[k])); s+=b*(W[k]||0)+(v-b)*(W[k+'_over']||0); }
      else if(W[k]) s+=v*W[k];
    }
    return s;
  }

  // Rank every usable item for one spec at one level. Returns the ordered pool for each row ([score, item] pairs),
  // plus what the page explains: weights, caps and rooms, armor tiers, weapon mode (normal/dual/twohand) and weapon notes.
  function rankRows(D,key,L,fac,inclNoSrc,keepArmor){
    const S=D.specs[key];
    const W=weightsAt(S,L), cap=capAt(S,L), room=roomAt(S,L), bit=CLASS_BIT[S.cls];
    const pools={}; ROWS.forEach(r=>pools[r]=[]);
    let usable=0;
    for(const it of D.items){
      if(it[F.req]>L) continue;
      if(it[F.mask] && !(it[F.mask] & bit)) continue;
      if(fac && it[F.faction] && it[F.faction]!==fac) continue;
      if((it[F.flags]&2) && !inclNoSrc) continue;
      const rs=rowsFor(it,S,L); if(!rs.length) continue;
      usable++;
      for(const r of rs) pools[r].push([score(it,W,room[r]),it]);
    }
    const tiers=armorTiers(S.cls,L), usedType={}, anyArmor=freeArmor(S,keepArmor);
    for(const r of ROWS){
      if(anyArmor || !ARMOR_ROWS.has(r)) continue;
      const t=tiers.find(t=>pools[r].some(x=>x[1][F.type]===t));
      if(t){ pools[r]=pools[r].filter(x=>x[1][F.type]===t); usedType[r]=t; }
    }
    // ---- weapons: two-hander alone, or a one-hander plus an off-hand, or two one-handers (dual-wield specs) ----
    const byScore=(a,b)=>b[0]-a[0]||b[1][F.ilvl]-a[1][F.ilvl];
    const pick2=(pool)=>{    // best valid main hand + off hand pair from one-handers, then the next best
      const seen=new Set(), cand=[];
      for(const x of pool.sort(byScore)){
        const sl=x[1][F.equip]; if(!['One-Hand','Main Hand','Off Hand (Weapon)'].includes(sl)) continue;
        if(seen.has(x[1][F.name])) continue; seen.add(x[1][F.name]); cand.push(x);
      }
      const mhOK=sl=>sl!=='Off Hand (Weapon)', ohOK=sl=>sl!=='Main Hand';
      let best=null; const lim=Math.min(cand.length,40);
      for(let i=0;i<lim;i++) for(let j=i+1;j<lim;j++){
        const a=cand[i][1][F.equip], b=cand[j][1][F.equip];
        if(!((mhOK(a)&&ohOK(b))||(mhOK(b)&&ohOK(a)))) continue;
        const v=cand[i][0]+cand[j][0]; if(!best||v>best[0]) best=[v,i,j];
      }
      if(!best) return {order:cand, score:cand.length?cand[0][0]:-Infinity};
      let o=[cand[best[1]],cand[best[2]]]; if(!mhOK(o[0][1][F.equip])||!ohOK(o[1][1][F.equip])) o.reverse();
      return {order:o.concat(cand.filter((x,k)=>k!==best[1]&&k!==best[2])), score:best[0]};
    };
    const origW=pools['Weapon'].slice(), origO=pools['Off Hand'].slice();
    const top2hAll=pools['Weapon'].filter(x=>x[1][F.equip]==='Two-Hand').sort(byScore);
    let isDual=DUAL_SPECS.has(key);
    if(PAIR_OR_2H.has(S.cls)){
      const pr=pick2(pools['Weapon'].concat(pools['Off Hand']));
      isDual = !(top2hAll.length && top2hAll[0][0] >= pr.score);
    }
    if(TWOHAND_SPECS.has(key) && top2hAll.length){
      pools['Weapon']=top2hAll; pools['Off Hand']=[];
    }
    let ohMode='normal', weaponNotes=[];
    if(isDual){
      const order=pick2(pools['Weapon'].concat(pools['Off Hand'])).order;
      pools['Weapon']=order; pools['Off Hand']=[]; ohMode='dual';
      weaponNotes=['Dual wield: #1 main hand, #2 off hand.'];
    } else if(TWOHAND_SPECS.has(key) && top2hAll.length){
      ohMode='twohand';
      weaponNotes=['Two-handed spec: no off-hand.'];
    } else {
      const top2h=pools['Weapon'].filter(x=>x[1][F.equip]==='Two-Hand').sort(byScore);
      const top1h=pools['Weapon'].filter(x=>x[1][F.equip]!=='Two-Hand').sort(byScore);
      const ohs=pools['Off Hand'].slice().sort(byScore);
      const oneHandBest=top1h.length? top1h[0][0] + ((ohs.find(x=>x[1][F.name]!==top1h[0][1][F.name])||[0])[0]) : -Infinity;
      if(top2h.length && top2h[0][0] > oneHandBest){
        pools['Weapon']=top2h; pools['Off Hand']=[]; ohMode='twohand';
        weaponNotes=['Two-handed: scores higher than your best one-hander plus off-hand.'];
      } else if(top1h.length){
        pools['Weapon']=top1h;
        if(top2h.length) weaponNotes=['One-handed: your best one-hander plus off-hand scores higher than any two-hander.'];
      }
    }
    // ---- weapons picked by damage simulation (precomputed for every level; stat weights can't see weapon speed or type) ----
    const sims=(D.wsim&&D.wsim[key]&&D.wsim[key][L])||[];
    if(sims.length){
      const speedOf=it=>it[F.speed]??null;
      const sigOf=it=>JSON.stringify([it[F.equip],it[F.type],speedOf(it),Object.entries(it[F.stats]).sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0)]);
      const ONE=['One-Hand','Main Hand','Off Hand (Weapon)'];
      for(const [im,io] of sims){
        const sm=sigOf(D.items[im]), so=(io!==null&&io!==undefined)?sigOf(D.items[io]):null;
        const xm=origW.find(x=>sigOf(x[1])===sm);
        const xo=so?origO.concat(origW).find(x=>sigOf(x[1])===so && (!xm||x[1][F.name]!==xm[1][F.name])):null;
        if(!xm || (so && !xo)) continue;                       // not available with the current filters: try the next best
        const simNote='#1 chosen by damage simulation (weapon speed and type count), the rest by score.';
        if(xm[1][F.equip]==='Two-Hand'){
          pools['Weapon']=[xm].concat(origW.filter(x=>x[1][F.equip]==='Two-Hand'&&x!==xm).sort(byScore)); pools['Off Hand']=[]; ohMode='twohand';
          weaponNotes=[TWOHAND_SPECS.has(key)?'Two-handed spec: no off-hand.':'Two-handed: simulates higher than your best pair of one-handers.',simNote];
        } else if(xo && ONE.includes(xo[1][F.equip]) && (DUAL_SPECS.has(key)||PAIR_OR_2H.has(S.cls))){
          const rest=origW.concat(origO).filter(x=>ONE.includes(x[1][F.equip])&&x[1][F.name]!==xm[1][F.name]&&x[1][F.name]!==xo[1][F.name]).sort(byScore);
          const seen=new Set(), uniq=[]; for(const x of rest){ if(seen.has(x[1][F.name])) continue; seen.add(x[1][F.name]); uniq.push(x); }
          pools['Weapon']=[xm,xo].concat(uniq); pools['Off Hand']=[]; ohMode='dual';
          weaponNotes=['Dual wield: #1 main hand, #2 off hand, both chosen by damage simulation (weapon speed and type count).'];
        } else {
          pools['Weapon']=[xm].concat(origW.filter(x=>x[1][F.equip]!=='Two-Hand'&&x!==xm).sort(byScore));
          if(ohMode!=='normal'){ pools['Off Hand']=origO; ohMode='normal'; }
          weaponNotes=[simNote];
        }
        break;
      }
    }
    const ordered={};
    for(const r of ROWS){
      const keepOrder = r==='Weapon' && (ohMode==='dual' || sims.length);
      ordered[r]=keepOrder ? pools[r] : pools[r].sort(byScore);
    }
    // ---- unique-equipped groups: you wear #1 and #2 of Rings and Trinkets, so #2 must be wearable with #1 ----
    const grp=uniqueOf(D);
    for(const r of PAIR_ROWS){
      const o=ordered[r], g=o.length>1 && grp[o[0][1][F.id]];
      if(!g || grp[o[1][1][F.id]]!==g) continue;
      const j=o.findIndex((x,k)=>k>1 && grp[x[1][F.id]]!==g);  // the best item outside #1's group moves up to #2
      if(j>1) o.splice(1,0,o.splice(j,1)[0]);
    }
    return {S,W,cap,room,tiers,usedType,anyArmor,usable,ohMode,weaponNotes,rows:ordered};
  }

  const api={F,CLASS_BIT,MELEE,RANGED_OK,RELIC,SHIELD,DUAL,DUAL_SPECS,TWOHAND_SPECS,PAIR_OR_2H,ARMOR,ARMOR_ROWS,ROWS,PAIR_ROWS,
    uniqueOf,armorOK,armorTiers,freeArmor,rowsFor,weightsAt,capAt,roomAt,score,rankRows};
  root.GearRank=api;
  if(typeof module==='object'&&module.exports) module.exports=api;
})(typeof window!=='undefined'?window:globalThis);
