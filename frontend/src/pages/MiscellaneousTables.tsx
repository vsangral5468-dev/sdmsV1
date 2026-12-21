import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ToastFn, UserInfo } from '../types';
import { miscellaneousApi as api } from '../services/miscellaneousApi';
import './MiscellaneousTables.css';

type Sub = { id: string; name: string };
type Category = { id: string; name: string; subcategories: Sub[] };
type Column = { id: string; name: string; data_type: string; options: string[] };
type FileMeta = { id: string; original_filename: string; size_bytes: number };
type Row = { id: string; serial_no: number; created_at: string; updated_at: string; values: Record<string,string>; attachments: FileMeta[] };
type Summary = { id: string; name: string; description?: string; category_name: string; subcategory_name?: string; row_count: number; updated_at: string };

export function MiscellaneousTables({ token, user, toast }: { token: string; user: UserInfo; toast: ToastFn }) {
  const admin = ['admin','system_admin','super_admin'].includes((user.role || '').toLowerCase());
  const [categories,setCategories] = useState<Category[]>([]);
  const [tables,setTables] = useState<Summary[]>([]);
  const [category,setCategory] = useState('');
  const [subcategory,setSubcategory] = useState('');
  const [tableId,setTableId] = useState('');
  const [columns,setColumns] = useState<Column[]>([]);
  const [rows,setRows] = useState<Row[]>([]);
  const [canManage,setCanManage] = useState(false);
  const [dateFrom,setDateFrom] = useState('');
  const [dateTo,setDateTo] = useState('');
  const [categoryName,setCategoryName] = useState('');
  const [subcategoryName,setSubcategoryName] = useState('');
  const [tableName,setTableName] = useState('');
  const [description,setDescription] = useState('');
  const [columnName,setColumnName] = useState('');
  const [columnType,setColumnType] = useState('text');
  const [options,setOptions] = useState('');
  const [showCategory,setShowCategory] = useState(false);
  const [showSubcategory,setShowSubcategory] = useState(false);
  const [showTable,setShowTable] = useState(false);
  const [showColumn,setShowColumn] = useState(false);
  const [cells,setCells] = useState<Record<string,Record<string,string>>>({});
  const [search,setSearch] = useState('');
  const [busy,setBusy] = useState(false);
  const [loading,setLoading] = useState(true);

  const loadCategories = useCallback(async () => {
    const result = await api.categories(token);
    setCategories(result.items || []);
    setCanManage(Boolean(result.can_manage_categories));
    if (!category && result.items?.length) setCategory(result.items[0].id);
  },[token,category]);
  const loadTables = useCallback(async () => {
    if (!category) return;
    const result = await api.tables(token,category,subcategory || undefined,dateFrom || undefined,dateTo || undefined);
    setTables(result.items || []);
  },[token,category,subcategory,dateFrom,dateTo]);
  const loadTable = useCallback(async () => {
    if (!tableId) return;
    const result = await api.table(token,tableId);
    setColumns(result.columns || []);
    setRows(result.rows || []);
    const next: Record<string,Record<string,string>> = {};
    (result.rows || []).forEach((r: Row) => { next[r.id] = { ...r.values }; });
    setCells(next);
  },[token,tableId]);

  useEffect(()=>{
    const timer=window.setTimeout(()=>{void loadCategories().catch(e=>toast(e instanceof Error?e.message:'Unable to load categories.','error')).finally(()=>setLoading(false));},0);
    return ()=>window.clearTimeout(timer);
  },[loadCategories,toast]);
  useEffect(()=>{
    const timer=window.setTimeout(()=>{void loadTables().catch(e=>toast(e instanceof Error?e.message:'Unable to load tables.','error'));},0);
    return ()=>window.clearTimeout(timer);
  },[loadTables,toast]);
  useEffect(()=>{
    const timer=window.setTimeout(()=>{void loadTable().catch(e=>toast(e instanceof Error?e.message:'Unable to load table.','error'));},0);
    return ()=>window.clearTimeout(timer);
  },[loadTable,toast]);

  const currentCategory = categories.find(c=>c.id===category);
  const currentTable = tables.find(t=>t.id===tableId);
  const filteredTables = useMemo(()=>tables.filter(t=>t.name.toLowerCase().includes(search.toLowerCase())),[tables,search]);
  const run = async (fn:()=>Promise<unknown>, message:string) => {
    setBusy(true);
    try { await fn(); toast(message,'success'); await loadCategories(); await loadTables(); if(tableId) await loadTable(); }
    catch(e) { toast(e instanceof Error?e.message:'Action failed','error'); }
    finally { setBusy(false); }
  };
  const addRow = async () => {
    setBusy(true);
    try { const row = await api.addRow(token,tableId); setRows(old=>[...old,{...row,values:{},attachments:[]}]); setCells(old=>({...old,[row.id]:{}})); }
    catch(e) { toast(e instanceof Error?e.message:'Could not add row','error'); }
    finally { setBusy(false); }
  };
  const openFile = async (id:string) => {
    try { const blob=await api.file(token,id); const url=URL.createObjectURL(blob); window.open(url,'_blank','noopener,noreferrer'); window.setTimeout(()=>URL.revokeObjectURL(url),60000); }
    catch(e) { toast(e instanceof Error?e.message:'Cannot open attachment','error'); }
  };
  const upload = async (rid:string,file?:File) => {
    if(!file)return;
    try { await api.upload(token,rid,file); toast('Attachment uploaded. It is not indexed.','success'); await loadTable(); }
    catch(e) { toast(e instanceof Error?e.message:'Upload failed','error'); }
  };
  const exportCsv = async () => {
    try {
      const response=await fetch(api.exportUrl(tableId,dateFrom||undefined,dateTo||undefined),{headers:{Authorization:'Bearer '+token}});
      if(!response.ok)throw new Error(await response.text());
      const blob=await response.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=(currentTable?.name||'miscellaneous')+'.csv';a.click();URL.revokeObjectURL(url);
    } catch(e) { toast(e instanceof Error?e.message:'Export failed','error'); }
  };
  if(loading)return <div className="misc-loading">Loading Miscellaneous Tables…</div>;

  return <div className="misc-module">
    <header className="misc-hero"><div><span className="misc-eyebrow">SMARTDMS / FLEXIBLE REGISTERS</span><h1>Miscellaneous Tables</h1><p>Build structured registers for office work, organise them by category and export records whenever required.</p></div><div className="misc-hero-mark"><span>▦</span><b>Dynamic workspace</b><small>Categories · Tables · Records</small></div></header>
    <div className="misc-stats"><div><span>Categories</span><b>{categories.length}</b></div><div><span>Tables in category</span><b>{tables.length}</b></div><div><span>Rows in selected table</span><b>{rows.length}</b></div><div><span>Signed-in role</span><b>{admin?'Administrator':'User'}</b></div></div>
    <div className="misc-layout">
      <aside className="misc-sidebar">
        <div className="misc-side-head"><div><small>ORGANISE</small><h2>Categories</h2></div>{canManage&&<button className="misc-icon-btn" onClick={()=>setShowCategory(v=>!v)}>＋</button>}</div>
        {showCategory&&<form className="misc-mini-form" onSubmit={e=>{e.preventDefault();run(async()=>{await api.createCategory(token,categoryName);setCategoryName('');setShowCategory(false);},'Category created.');}}><input required value={categoryName} onChange={e=>setCategoryName(e.target.value)} placeholder="Category name"/><button disabled={busy}>Add</button></form>}
        <div className="misc-category-list">{categories.map(c=><div key={c.id}><button className={'misc-category '+(category===c.id?'active':'')} onClick={()=>{setCategory(c.id);setSubcategory('');setTableId('');}}><span>▣</span>{c.name}<small>{c.subcategories.length}</small></button>{category===c.id&&<div className="misc-sub-list"><button className={!subcategory?'selected':''} onClick={()=>setSubcategory('')}>All tables</button>{c.subcategories.map(s=><button key={s.id} className={subcategory===s.id?'selected':''} onClick={()=>setSubcategory(s.id)}>{s.name}</button>)}{canManage&&<button className="misc-add-sub" onClick={()=>setShowSubcategory(v=>!v)}>＋ Add subcategory</button>}</div>}</div>)}</div>
        {showSubcategory&&<form className="misc-mini-form" onSubmit={e=>{e.preventDefault();run(async()=>{await api.createSubcategory(token,category,subcategoryName);setSubcategoryName('');setShowSubcategory(false);},'Subcategory created.');}}><input required value={subcategoryName} onChange={e=>setSubcategoryName(e.target.value)} placeholder="Subcategory name"/><button disabled={busy}>Add</button></form>}
        <div className="misc-side-note"><b>Category controls</b><small>Only administrators can create categories and subcategories. All signed-in users can work with tables.</small></div>
      </aside>
      <section className="misc-main">
        {!tableId ? <>
          <div className="misc-toolbar"><div><span className="misc-section-kicker">TABLE LIBRARY</span><h2>{currentCategory?.name||'Select a category'}</h2><p>{subcategory?(currentCategory?.subcategories.find(s=>s.id===subcategory)?.name||'Subcategory'):'All tables in this category'}</p></div><div className="misc-toolbar-actions"><input className="misc-search" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search tables…"/><button className="misc-primary" disabled={!category} onClick={()=>setShowTable(v=>!v)}>＋ New table</button></div></div>
          <div className="misc-date-filter"><label>Created from<input type="date" value={dateFrom} onChange={e=>setDateFrom(e.target.value)}/></label><label>Created to<input type="date" value={dateTo} onChange={e=>setDateTo(e.target.value)}/></label><button onClick={()=>{setDateFrom('');setDateTo('');}}>Clear dates</button></div>
          {showTable&&<form className="misc-builder" onSubmit={e=>{e.preventDefault();run(async()=>{const t=await api.createTable(token,{name:tableName,description,category_id:category,subcategory_id:subcategory||null});setTableName('');setDescription('');setShowTable(false);setTableId(t.id);},'Table created.');}}><h3>Create table</h3><label>Table name<input required value={tableName} onChange={e=>setTableName(e.target.value)} placeholder="e.g. Vehicle maintenance register"/></label><label>Description<input value={description} onChange={e=>setDescription(e.target.value)} placeholder="Optional description"/></label><label>Subcategory<select value={subcategory} onChange={e=>setSubcategory(e.target.value)}><option value="">No subcategory</option>{currentCategory?.subcategories.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label><div className="misc-form-actions"><button type="button" className="misc-quiet" onClick={()=>setShowTable(false)}>Cancel</button><button className="misc-primary" disabled={busy}>Create table</button></div></form>}
          <div className="misc-table-cards">{filteredTables.map(t=><button key={t.id} className="misc-table-card" onClick={()=>setTableId(t.id)}><span className="misc-table-card-icon">▤</span><span className="misc-table-card-copy"><b>{t.name}</b><small>{t.description||t.subcategory_name||t.category_name}</small><em>{t.row_count} records · Updated {new Date(t.updated_at).toLocaleDateString()}</em></span><span className="misc-card-arrow">↗</span></button>)}</div>
          {!filteredTables.length&&<div className="misc-empty"><span>▦</span><b>No tables found</b><p>Create the first table in this category. Add custom headings and rows after opening it.</p></div>}
        </> : <>
          <div className="misc-toolbar"><div><button className="misc-back" onClick={()=>setTableId('')}>← All tables</button><span className="misc-section-kicker">{currentTable?.category_name} / {currentTable?.subcategory_name||'GENERAL'}</span><h2>{currentTable?.name||'Table workspace'}</h2><p>{currentTable?.description||'Editable register'}</p></div><div className="misc-toolbar-actions"><button className="misc-quiet" onClick={exportCsv}>↓ Export CSV</button><button className="misc-primary" onClick={addRow} disabled={busy}>＋ Add row</button><button className="misc-danger" onClick={()=>{if(confirm('Delete this table?'))run(()=>api.deleteTable(token,tableId),'Table deleted.').then(()=>setTableId(''));}}>Delete table</button></div></div>
          <div className="misc-table-tools"><button onClick={()=>setShowColumn(v=>!v)}>＋ Add heading</button><span>Created and last-updated timestamps are system-managed.</span></div>
          {showColumn&&<form className="misc-builder misc-column-builder" onSubmit={e=>{e.preventDefault();run(async()=>{await api.addColumn(token,tableId,{name:columnName,data_type:columnType,options:options.split(',').map(x=>x.trim()).filter(Boolean)});setColumnName('');setOptions('');setShowColumn(false);},'Heading added.');}}><label>Heading<input required value={columnName} onChange={e=>setColumnName(e.target.value)} placeholder="Column heading"/></label><label>Field type<select value={columnType} onChange={e=>setColumnType(e.target.value)}><option value="text">Text</option><option value="number">Number</option><option value="date">Date</option><option value="datetime">Date & time</option><option value="dropdown">Dropdown</option></select></label>{columnType==='dropdown'&&<label>Options<input value={options} onChange={e=>setOptions(e.target.value)} placeholder="Open, Pending, Closed"/></label>}<div className="misc-form-actions"><button type="button" className="misc-quiet" onClick={()=>setShowColumn(false)}>Cancel</button><button className="misc-primary" disabled={busy}>Add heading</button></div></form>}
          <div className="misc-grid-wrap"><table className="misc-grid"><thead><tr><th>S.No.</th>{columns.map(c=><th key={c.id}>{c.name}<button title="Delete heading" onClick={()=>{if(confirm('Delete heading '+c.name+' and its values?'))run(()=>api.deleteColumn(token,c.id),'Heading deleted.');}}>×</button></th>)}<th>Created</th><th>Last updated</th><th>Attachments</th><th>Actions</th></tr></thead><tbody>{rows.map(r=><tr key={r.id}><td className="misc-serial">{r.serial_no}</td>{columns.map(c=><td key={c.id}>{c.data_type==='dropdown'?<select value={cells[r.id]?.[c.id]||''} onChange={e=>setCells(old=>({...old,[r.id]:{...(old[r.id]||{}),[c.id]:e.target.value}}))}><option value="">—</option>{(c.options||[]).map(o=><option key={o}>{o}</option>)}</select>:<input type={c.data_type==='datetime'?'datetime-local':c.data_type} value={cells[r.id]?.[c.id]||''} onChange={e=>setCells(old=>({...old,[r.id]:{...(old[r.id]||{}),[c.id]:e.target.value}}))} placeholder="—"/>}</td>)}<td>{new Date(r.created_at).toLocaleString()}</td><td>{new Date(r.updated_at).toLocaleString()}</td><td><div className="misc-attachments">{r.attachments.map(a=><button key={a.id} title={a.original_filename} onClick={()=>openFile(a.id)}>↗ {a.original_filename}</button>)}<label className="misc-upload">＋ Attach<input type="file" onChange={e=>{upload(r.id,e.target.files?.[0]);e.currentTarget.value='';}}/></label></div></td><td><div className="misc-row-actions"><button title="Save row" onClick={()=>run(()=>api.updateRow(token,r.id,cells[r.id]||{}),'Row saved.')}>✓</button><button title="Delete row" onClick={()=>{if(confirm('Delete this row and its attachments?'))run(()=>api.deleteRow(token,r.id),'Row deleted.');}}>×</button></div></td></tr>)}</tbody></table>{!rows.length&&<div className="misc-empty compact">No records yet. Add the first row.</div>}</div>
          <div className="misc-grid-footer"><span>{rows.length} records · {columns.length} custom headings</span><span>Attachments are stored separately and never indexed.</span></div>
        </>}
      </section>
    </div>
  </div>;
}
