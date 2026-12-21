import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { ToastFn } from '../types';
import { createNGHelpDesk, deleteNGHelpDesk, exportNGHelpDesk, listNGHelpDesk, updateNGHelpDesk, type NGHelpDeskPayload, type NGHelpDeskRecord } from '../services/smartdmsApi';

const choices: Record<string, string[]> = { Query: ['Satisfied','Forward'], Troubleshoot: ['Solved','Not Solved'], Configure: ['Complete','Pending'], Request: ['Approved','Pending'], Other: ['Other'] };
const fresh = (): NGHelpDeskPayload => ({ occurred_at: new Date().toISOString().slice(0,16), office_name: '', purpose: 'Query', response: 'Satisfied', remarks: '' });
function saveBlob(blob: Blob, name: string) { const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href=url; a.download=name; a.click(); URL.revokeObjectURL(url); }

export function NGHelpDesk({toast,onBack}:{toast:ToastFn;onBack:()=>void}) {
 const [rows,setRows]=useState<NGHelpDeskRecord[]>([]), [form,setForm]=useState<NGHelpDeskPayload>(fresh), [edit,setEdit]=useState<string|null>(null);
 const [from,setFrom]=useState(''), [to,setTo]=useState(''), [loading,setLoading]=useState(false), [saving,setSaving]=useState(false);
 const load=useCallback(async()=>{try{const r=await listNGHelpDesk({date_from:from||undefined,date_to:to||undefined});setRows(r.items||[]);}catch(e){toast(e instanceof Error?e.message:'Unable to load records.','error');setRows([]);}finally{setLoading(false);}},[from,to,toast]);
 useEffect(()=>{const timer=window.setTimeout(()=>{void load();},0);return ()=>window.clearTimeout(timer);},[load]);
 const change=(key:keyof NGHelpDeskPayload,value:string)=>setForm(v=>({...v,[key]:value}));
 const reset=()=>{setForm(fresh());setEdit(null);};
 const submit=async(e:FormEvent)=>{e.preventDefault();setSaving(true);try{const data={...form,occurred_at:new Date(form.occurred_at).toISOString(),office_name:form.office_name.trim()};if(edit)await updateNGHelpDesk(edit,data);else await createNGHelpDesk(data);toast('NG Help Desk record saved.','success');reset();await load();}catch(err){toast(err instanceof Error?err.message:'Save failed.','error');}finally{setSaving(false);}};
 const editRow=(r:NGHelpDeskRecord)=>{setEdit(r.id);setForm({occurred_at:new Date(new Date(r.occurred_at).getTime()-new Date(r.occurred_at).getTimezoneOffset()*60000).toISOString().slice(0,16),office_name:r.office_name,purpose:r.purpose,response:r.response,remarks:r.remarks||''});};
 const remove=async(r:NGHelpDeskRecord)=>{if(!window.confirm('Delete record #'+r.serial_no+'?'))return;try{await deleteNGHelpDesk(r.id);toast('Record deleted.','success');if(edit===r.id)reset();await load();}catch(e){toast(e instanceof Error?e.message:'Delete failed.','error');}};
 const exportFile=async(format:'pdf'|'csv')=>{try{saveBlob(await exportNGHelpDesk(format,{date_from:from||undefined,date_to:to||undefined}),'NG_Help_Desk.'+format);toast('Report exported.','success');}catch(e){toast(e instanceof Error?e.message:'Export failed.','error');}};
 return <div className="ng-helpdesk-page">
  <div className="page-heading"><div><span className="eyebrow">REPORTS / REGISTER</span><h1>NG Help Desk</h1><p>Record office queries, troubleshooting, configuration and requests.</p></div><button className="button secondary" onClick={onBack}>← Back to reports</button></div>
  <section className="panel ng-helpdesk-form"><div className="panel-heading"><div><h2>{edit?'Edit record':'Add help desk record'}</h2><p>Response choices follow the selected Purpose.</p></div></div>
   <form className="form-grid" onSubmit={submit}>
    <label>Date &amp; time<input type="datetime-local" required value={form.occurred_at} onChange={e=>change('occurred_at',e.target.value)}/></label>
    <label>Office name<input required maxLength={500} value={form.office_name} onChange={e=>change('office_name',e.target.value)} /></label>
    <label>Purpose<select value={form.purpose} onChange={e=>{const p=e.target.value as NGHelpDeskPayload['purpose'];setForm(v=>({...v,purpose:p,response:choices[p][0]}));}}>{Object.keys(choices).map(v=><option key={v}>{v}</option>)}</select></label>
    <label>Response<select value={form.response} onChange={e=>change('response',e.target.value)}>{choices[form.purpose].map(v=><option key={v}>{v}</option>)}</select></label>
    <label className="ng-helpdesk-full">Remarks<textarea rows={3} value={form.remarks||''} onChange={e=>change('remarks',e.target.value)}/></label>
    <div className="ng-helpdesk-full form-actions"><button className="button primary" disabled={saving}>{saving?'Saving…':edit?'Update record':'Save record'}</button>{edit&&<button type="button" className="button secondary" onClick={reset}>Cancel</button>}</div>
   </form>
  </section>
  <section className="panel ng-helpdesk-list"><div className="panel-heading"><div><h2>NG Help Desk register</h2><p>{rows.length} records · PostgreSQL</p></div><div className="ng-helpdesk-exports"><button className="button secondary tiny" onClick={()=>void exportFile('pdf')}>Export PDF</button><button className="button secondary tiny" onClick={()=>void exportFile('csv')}>Export CSV</button></div></div>
   <div className="ng-helpdesk-filters"><label>From<input type="date" value={from} onChange={e=>setFrom(e.target.value)}/></label><label>To<input type="date" value={to} onChange={e=>setTo(e.target.value)}/><button className="button secondary tiny" onClick={()=>{setFrom('');setTo('');}}>Clear</button></label></div>
   <div className="table-scroll"><table><thead><tr><th>S.NO</th><th>DATE &amp; TIME</th><th>OFFICE NAME</th><th>PURPOSE</th><th>RESPONSE</th><th>REMARKS</th><th>ACTIONS</th></tr></thead><tbody>{loading?<tr><td colSpan={7}>Loading…</td></tr>:rows.length===0?<tr><td colSpan={7}>No records found.</td></tr>:rows.map(r=><tr key={r.id}><td>{r.serial_no}</td><td>{new Date(r.occurred_at).toLocaleString()}</td><td>{r.office_name}</td><td>{r.purpose}</td><td>{r.response}</td><td>{r.remarks||'—'}</td><td><div className="inline-actions"><button className="button secondary tiny" onClick={()=>editRow(r)}>Edit</button><button className="button secondary tiny" onClick={()=>void remove(r)}>Delete</button></div></td></tr>)}</tbody></table></div>
  </section>
 </div>;
}
