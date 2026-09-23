// Minimal escape-first Markdown renderer for KYBELE training material.
// The whole source is escaped once up front, so raw HTML inside a .md file can
// never become live markup: every tag in the output is emitted by this file.
// Depends on esc() and slug() from app.js, which is loaded after this script.

const MD_SAFE_SCHEME=/^(?:https?:|mailto:)/i,MD_BARE_URL=/\bhttps?:\/\/[^\s<>()]+[^\s<>().,;:!?]/g;

function parseFrontMatter(text=''){
  const source=String(text).replace(/\r\n?/g,'\n'),match=source.match(/^---\n([\s\S]*?)\n---\n?/);
  if(!match)return{meta:{},body:source};
  const meta={};
  match[1].split('\n').forEach(line=>{
    const pair=line.match(/^([A-Za-z_][\w-]*)\s*:\s*(.*)$/);
    if(pair)meta[pair[1]]=pair[2].trim().replace(/^["']|["']$/g,'');
  });
  return{meta,body:source.slice(match[0].length)};
}

function renderMarkdown(text=''){
  const lines=esc(String(text).replace(/\r\n?/g,'\n')).split('\n'),headings=[],used=new Map(),out=[];
  let i=0;
  while(i<lines.length){
    const line=lines[i];
    if(!line.trim()){i++;continue}
    const fence=line.match(/^\s*```\s*([\w+-]*)\s*$/);
    if(fence){
      const body=[];
      for(i++;i<lines.length&&!/^\s*```\s*$/.test(lines[i]);i++)body.push(lines[i]);
      i++;
      out.push(`<pre class="md-code"><code${fence[1]?` class="language-${fence[1]}"`:''}>${body.join('\n')}</code></pre>`);
      continue;
    }
    const heading=line.match(/^(#{1,4})\s+(.+?)\s*#*\s*$/);
    if(heading){
      const level=heading[1].length,label=heading[2],id=mdHeadingId(label,used);
      headings.push({level,id,label});
      out.push(`<h${level} id="${id}">${mdInline(label)}</h${level}>`);
      i++;continue;
    }
    if(/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)){out.push('<hr>');i++;continue}
    if(/^\s*&gt;/.test(line)){
      const body=[];
      for(;i<lines.length&&/^\s*&gt;/.test(lines[i]);i++)body.push(lines[i].replace(/^\s*&gt;\s?/,''));
      out.push(`<blockquote>${renderMarkdown(mdUnescape(body.join('\n'))).html}</blockquote>`);
      continue;
    }
    if(line.includes('|')&&/^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/.test(lines[i+1]||'')){
      const table=[];
      for(;i<lines.length&&lines[i].includes('|')&&lines[i].trim();i++)table.push(lines[i]);
      out.push(mdTable(table));
      continue;
    }
    if(/^\s*(?:[-*+]|\d+\.)\s+/.test(line)){
      const block=[];
      for(;i<lines.length&&lines[i].trim()&&!/^\s*(?:```|#{1,4}\s)/.test(lines[i]);i++)block.push(lines[i]);
      out.push(mdList(block));
      continue;
    }
    const paragraph=[];
    for(;i<lines.length&&lines[i].trim()&&!/^\s*(?:```|&gt;|#{1,4}\s|[-*+]\s|\d+\.\s|-{3,}\s*$)/.test(lines[i]);i++)paragraph.push(lines[i]);
    if(!paragraph.length){out.push(mdInline(lines[i]));i++;continue}
    out.push(`<p>${mdInline(paragraph.join('\n'))}</p>`);
  }
  return{html:out.join('\n'),headings};
}

function mdList(block){
  const items=[];
  block.forEach(line=>{
    const marker=line.match(/^(\s*)(?:([-*+])|(\d+)\.)\s+(.*)$/);
    if(!marker){if(items.length)items[items.length-1].text+=` ${line.trim()}`;return}
    items.push({depth:marker[1].length>=2?1:0,ordered:Boolean(marker[3]),text:marker[4]});
  });
  // A change of marker type at the top level starts a new list rather than
  // absorbing the items into the previous one.
  const runs=[];
  items.forEach(item=>{
    const run=runs[runs.length-1];
    if(run&&(item.depth||run.ordered===item.ordered))run.items.push(item);
    else runs.push({ordered:item.ordered,items:[item]});
  });
  return runs.map(run=>{
    const parts=[];
    let nested=[];
    // A sub-list belongs inside the <li> above it, not beside it.
    const flush=()=>{if(nested.length&&parts.length)parts[parts.length-1]=parts[parts.length-1].replace(/<\/li>$/,`<ul class="md-nested">${nested.join('')}</ul></li>`);nested=[]};
    run.items.forEach(item=>{
      if(item.depth){nested.push(`<li>${mdInline(item.text)}</li>`);return}
      flush();
      parts.push(`<li>${mdInline(item.text)}</li>`);
    });
    flush();
    const tag=run.ordered?'ol':'ul';
    return `<${tag} class="md-list">${parts.join('')}</${tag}>`;
  }).join('');
}

function mdTable(rows){
  const align=mdCells(rows[1]).map(cell=>cell.startsWith(':')&&cell.endsWith(':')?'center':cell.endsWith(':')?'right':cell.startsWith(':')?'left':'');
  const cell=(value,index,tag)=>`<${tag}${align[index]?` style="text-align:${align[index]}"`:''}>${mdInline(value)}</${tag}>`;
  const head=mdCells(rows[0]).map((value,index)=>cell(value,index,'th')).join('');
  const body=rows.slice(2).map(row=>`<tr>${mdCells(row).map((value,index)=>cell(value,index,'td')).join('')}</tr>`).join('');
  return `<div class="md-table-wrap"><table class="md-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function mdCells(row=''){return row.trim().replace(/^\||\|$/g,'').split('|').map(value=>value.trim())}

// Generated tags are parked as placeholders so that later rules cannot rewrite
// them — without this, the bare-URL rule re-links the href of a finished anchor.
function mdInline(text=''){
  const held=[],hold=value=>`\u0000${held.push(value)-1}\u0000`;
  return text
    .replace(/`([^`]+)`/g,(match,code)=>hold(`<code>${code}</code>`))
    .replace(/!\[([^\]]*)\]\(((?:[^()\s]|\([^()\s]*\))+)(?:\s+&quot;[^)]*&quot;)?\)/g,(match,alt,src)=>{const href=mdURL(src,true);return href?hold(`<img src="${href}" alt="${alt}" loading="lazy">`):alt})
    .replace(/\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)(?:\s+&quot;[^)]*&quot;)?\)/g,(match,label,target)=>{const href=mdURL(target);return href?`${hold(`<a href="${href}"${/^https?:/i.test(href)?' target="_blank" rel="noreferrer"':''}>`)}${label}${hold('</a>')}`:label})
    .replace(MD_BARE_URL,url=>`${hold(`<a href="${url}" target="_blank" rel="noreferrer">`)}${url}${hold('</a>')}`)
    .replace(/\*\*([^*]+)\*\*|__([^_]+)__/g,(match,a,b)=>`<strong>${a||b}</strong>`)
    .replace(/(^|[\s(])[*_]([^*_\n]+)[*_](?=$|[\s).,;:!?])/g,(match,lead,body)=>`${lead}<em>${body}</em>`)
    .replace(/ {2,}\n/g,'<br>')
    .replace(/\n/g,' ')
    .replace(/\u0000(\d+)\u0000/g,(match,index)=>held[Number(index)]);
}

// Relative paths stay as-is; absolute URLs must use an allowed scheme, so
// javascript: and non-image data: URLs fall back to plain text.
function mdURL(value='',image=false){
  const url=value.trim();
  if(image&&/^data:image\/(?:png|jpeg|gif|webp|svg\+xml);base64,[\w+/=]+$/i.test(url))return url;
  if(/^[a-z][a-z0-9+.-]*:/i.test(url))return MD_SAFE_SCHEME.test(url)?url:'';
  return /^(?:[\w./#?-]|&amp;|&#39;)+$/.test(url)?url:'';
}

function mdHeadingId(label,used){
  const base=slug(mdUnescape(label).replace(/[`*_[\]()]/g,''))||'section',count=(used.get(base)||0)+1;
  used.set(base,count);
  return count>1?`${base}-${count}`:base;
}

function mdUnescape(value=''){return value.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/&amp;/g,'&')}
