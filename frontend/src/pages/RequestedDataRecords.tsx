import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { ToastFn } from '../types';
import {
 addRequestedDataOption, createRequestedData, deleteRequestedData, exportRequestedData,
 getRequestedDataOptions, listRequestedData, updateRequestedData,
 type RequestedDataOption, type RequestedDataPayload, type RequestedDataRecord,
} from '../services/smartdmsApi';

const details:Record<string,string[]> = {
 Number:['Landline Number','Mobile Number'],
 IP:['Source IP','Destination IP','Public IP','Other'],
 MAC:['MAC Address'],
 'Cell ID':['Cell ID','LAC','TAC','CGI','ECGI','Tower ID','Other'],
};
const fresh=():RequestedDataPayload=>({
 requested_at:new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,16),
 identifier_type:'Number',identifier_detail:'Mobile Number',identifier_value:'',device_name:null,
 data_type:'CAF',tsp:'Airtel',date_from:new Date().toISOString().slice(0,10),
 date_to:new Date().toISOString().slice(0,10),received_date:null,request_id:null,
 originator:null,person_name:null,remarks:null,action_status:'Pending',
});
function localDateTime(value:string){const d=new Date(value);return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);}
function saveBlob(blob:Blob,name:string){const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);}
export function RequestedDataRecords({toast,onBack}:{toast:ToastFn;onBack:()=>void}){
 const [rows,setRows]=useState<RequestedDataRecord[]>([]),[form,setForm]=useState<RequestedDataPayload>(fresh),[edit,setEdit]=useState<string|null>(null);
 const [options,setOptions]=useState<RequestedDataOption[]>([]),[from,setFrom]=useState(''),[to,setTo]=useState('');
 const [statementFrom,setStatementFrom]=useState(''),[statementTo,setStatementTo]=useState('');
 const [loading,setLoading]=useState(false),[saving,setSaving]=useState(false);
 const [newType,setNewType]=useState(''),[newDevice,setNewDevice]=useState('');
 const loadOptions=useCallback(async()=>{try{const r=await getRequestedDataOptions();setOptions(r.items||[]);}catch(e){toast(e instanceof Error?e.message:'Unable to load dropdown options.','error');}},[toast]);
 const load=useCallback(async()=>{try{const p:Record<string,string>={};if(from)p.requested_from=from;if(to)p.requested_to=to;if(statementFrom)p.statement_from=statementFrom;if(statementTo)p.statement_to=statementTo;const r=await listRequestedData(p);setRows(r.items||[]);}catch(e){toast(e instanceof Error?e.message:'Unable to load records.','error');setRows([]);}finally{setLoading(false);}},[from,to,statementFrom,statementTo,toast]);
 useEffect(()=>{const timer=window.setTimeout(()=>{void loadOptions();},0);return ()=>window.clearTimeout(timer);},[loadOptions]);
 useEffect(()=>{const timer=window.setTimeout(()=>{void load();},0);return ()=>window.clearTimeout(timer);},[load]);
 const change=(key:keyof RequestedDataPayload,value:string|null)=>setForm(v=>({...v,[key]:value}));
 const reset=()=>{setForm(fresh());setEdit(null);};
 const addOption=async(category:'data_type'|'device_name',value:string)=>{if(!value.trim())return;try{await addRequestedDataOption(category,value.trim());toast('Custom option added.','success');if(category==='data_type'){setNewType('');setForm(v=>({...v,data_type:value.trim()}));}else{setNewDevice('');setForm(v=>({...v,device_name:value.trim()}));}await loadOptions();}catch(e){toast(e instanceof Error?e.message:'Unable to add option.','error');}};
 const submit=async(e:FormEvent)=>{e.preventDefault();setSaving(true);try{const data={...form,requested_at:new Date(form.requested_at).toISOString(),device_name:form.device_name||null,received_date:form.received_date||null,request_id:form.request_id||null,originator:form.originator||null,person_name:form.person_name||null,remarks:form.remarks||null};if(edit)await updateRequestedData(edit,data);else await createRequestedData(data);toast('Requested Data record saved.','success');reset();await load();}catch(e){toast(e instanceof Error?e.message:'Save failed.','error');}finally{setSaving(false);}};
 const editRow=(r:RequestedDataRecord)=>{setEdit(r.id);setForm({...r,requested_at:localDateTime(r.requested_at)});};
 const remove=async(r:RequestedDataRecord)=>{if(!window.confirm('Delete record #'+r.serial_no+'?'))return;try{await deleteRequestedData(r.id);toast('Record deleted.','success');if(edit===r.id)reset();await load();}catch(e){toast(e instanceof Error?e.message:'Delete failed.','error');}};
 const exportFile=async(format:'pdf'|'csv')=>{try{const p:Record<string,string>={};if(from)p.requested_from=from;if(to)p.requested_to=to;if(statementFrom)p.statement_from=statementFrom;if(statementTo)p.statement_to=statementTo;saveBlob(await exportRequestedData(format,p),'Requested_Data_Records.'+format);toast('Report exported.','success');}catch(e){toast(e instanceof Error?e.message:'Export failed.','error');}};
 const types=options.filter(o=>o.category==='data_type'),devices=options.filter(o=>o.category==='device_name');
 return <div className="ng-helpdesk-page requested-data-page">
  <div className="page-heading"><div><span className="eyebrow">REPORTS / REGISTER</span><h1>Requested Data Records</h1><p>Track data requests, identifiers, TSPs and statement periods.</p></div><button className="button secondary" onClick={onBack}>← Back to reports</button></div>
  <section className="panel ng-helpdesk-form"><div className="panel-heading"><div><h2>{edit?'Edit requested data record':'Add requested data record'}</h2><p>Dropdown choices are validated and custom Data Type / Device Name options can be added here.</p></div></div>
   <form className="form-grid" onSubmit={submit}>
    <label>Requested date &amp; time<input type="datetime-local" required value={form.requested_at} onChange={e=>change('requested_at',e.target.value)}/></label>
    <label>Identifier type<select value={form.identifier_type} onChange={e=>{const v=e.target.value;setForm(f=>({...f,identifier_type:v,identifier_detail:details[v][0],identifier_value:'',device_name:v==='MAC'?f.device_name:null}));}}>{Object.keys(details).map(v=><option key={v}>{v}</option>)}</select></label>
    <label>Identifier detail<select value={form.identifier_detail} onChange={e=>change('identifier_detail',e.target.value)}>{details[form.identifier_type].map(v=><option key={v}>{v}</option>)}</select></label>
    <label>{form.identifier_detail}<input required value={form.identifier_value} onChange={e=>change('identifier_value',e.target.value)} placeholder="Enter number, IP, MAC or cell/tower ID"/></label>
    <label>Data type<select required value={form.data_type} onChange={e=>change('data_type',e.target.value)}>{types.map(o=><option key={o.id} value={o.value}>{o.value}</option>)}</select></label>
    <div className="requested-option-add"><label>Add custom Data Type<input value={newType} onChange={e=>setNewType(e.target.value)} placeholder="New data type"/></label><button type="button" className="button secondary tiny" onClick={()=>void addOption('data_type',newType)}>+ Add option</button></div>
    <label>TSP<select value={form.tsp} onChange={e=>change('tsp',e.target.value)}>{['Airtel','Jio','VI','BSNL'].map(v=><option key={v}>{v}</option>)}</select></label>
    {form.identifier_type==='MAC'&&<>
     <label>Device name<select value={form.device_name||''} onChange={e=>change('device_name',e.target.value||null)}><option value="">Select device name</option>{devices.map(o=><option key={o.id} value={o.value}>{o.value}</option>)}</select></label>
     <div className="requested-option-add"><label>Add custom Device Name<input value={newDevice} onChange={e=>setNewDevice(e.target.value)} placeholder="Enter device name"/></label><button type="button" className="button secondary tiny" onClick={()=>void addOption('device_name',newDevice)}>+ Add option</button></div>
    </>}
    <label>Statement date from<input type="date" required value={form.date_from} onChange={e=>change('date_from',e.target.value)}/></label>
    <label>Statement date to<input type="date" required value={form.date_to} onChange={e=>change('date_to',e.target.value)}/></label>
    <label>Received date<input type="date" value={form.received_date||''} onChange={e=>change('received_date',e.target.value||null)}/></label>
    <label>Request ID<input value={form.request_id||''} onChange={e=>change('request_id',e.target.value)}/></label>
    <label>Originator<input value={form.originator||''} onChange={e=>change('originator',e.target.value)}/></label>
    <label>Name (manual entry)<input value={form.person_name||''} onChange={e=>change('person_name',e.target.value)}/></label>
    <label>Action<select value={form.action_status} onChange={e=>change('action_status',e.target.value)}><option>Pending</option><option>Submitted</option></select></label>
    <label className="ng-helpdesk-full">Remarks<textarea rows={3} value={form.remarks||''} onChange={e=>change('remarks',e.target.value)}/></label>
    <div className="ng-helpdesk-full form-actions"><button className="button primary" disabled={saving}>{saving?'Saving…':edit?'Update record':'Save record'}</button>{edit&&<button type="button" className="button secondary" onClick={reset}>Cancel</button>}</div>
   </form>
  </section>
  <section className="panel ng-helpdesk-list"><div className="panel-heading"><div><h2>Requested Data register</h2><p>{rows.length} records · PostgreSQL</p></div><div className="ng-helpdesk-exports"><button className="button secondary tiny" onClick={()=>void exportFile('pdf')}>Export PDF</button><button className="button secondary tiny" onClick={()=>void exportFile('csv')}>Export CSV</button></div></div>
   <div className="ng-helpdesk-filters requested-data-filters"><label>Requested from<input type="date" value={from} onChange={e=>setFrom(e.target.value)}/></label><label>Requested to<input type="date" value={to} onChange={e=>setTo(e.target.value)}/></label><label>Statement from<input type="date" value={statementFrom} onChange={e=>setStatementFrom(e.target.value)}/></label><label>Statement to<input type="date" value={statementTo} onChange={e=>setStatementTo(e.target.value)}/></label><button className="button secondary tiny" onClick={()=>{setFrom('');setTo('');setStatementFrom('');setStatementTo('');}}>Clear filters</button></div>
   <div className="table-scroll"><table className="requested-data-table"><thead><tr><th>S.No</th><th>Requested date</th><th>Identifier</th><th>Device</th><th>Data type</th><th>TSP</th><th>Statement period</th><th>Received</th><th>Request ID</th><th>Originator</th><th>Name</th><th>Action</th><th>Remarks</th><th>Manage</th></tr></thead><tbody>{loading?<tr><td colSpan={14}>Loading…</td></tr>:rows.length===0?<tr><td colSpan={14}>No records found.</td></tr>:rows.map(r=><tr key={r.id}><td>{r.serial_no}</td><td>{new Date(r.requested_at).toLocaleString()}</td><td>{r.identifier_type} / {r.identifier_detail}<br/>{r.identifier_value}</td><td>{r.device_name||'—'}</td><td>{r.data_type}</td><td>{r.tsp}</td><td>{r.date_from} – {r.date_to}</td><td>{r.received_date||'—'}</td><td>{r.request_id||'—'}</td><td>{r.originator||'—'}</td><td>{r.person_name||'—'}</td><td>{r.action_status}</td><td>{r.remarks||'—'}</td><td><div className="inline-actions"><button className="button secondary tiny" onClick={()=>editRow(r)}>Edit</button><button className="button secondary tiny" onClick={()=>void remove(r)}>Delete</button></div></td></tr>)}</tbody></table></div>
  </section>
 </div>;
}
