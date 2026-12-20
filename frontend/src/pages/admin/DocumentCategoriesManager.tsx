import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { ToastFn } from '../../types';
import {
  listDocCategories, createDocCategory, listDocSubcategories, createDocSubcategory,
  type DocCategory, type DocSubcategory
} from '../../services/adminMasterDataApi';

type Props = { token: string; toast: ToastFn };

export function DocumentCategoriesManager({ token, toast }: Props) {
  const [categories, setCategories] = useState<DocCategory[]>([]);
  const [subcategories, setSubcategories] = useState<DocSubcategory[]>([]);
  const [selectedCatId, setSelectedCatId] = useState('');

  // Form States
  const [catName, setCatName] = useState('');
  const [catCode, setCatCode] = useState('');
  const [subName, setSubName] = useState('');
  const [subCode, setSubCode] = useState('');
  const [saving, setSaving] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const cats = await listDocCategories(token);
      setCategories(cats.items || []);
    } catch {
      toast('Failed to load categories', 'error');
    }
  }, [token, toast]);

  useEffect(() => { void Promise.resolve().then(() => loadData()); }, [loadData]);

  useEffect(() => {
    if (!selectedCatId) { 
      queueMicrotask(() => setSubcategories([]));
      return; 
    }
    listDocSubcategories(token, selectedCatId)
      .then(res => setSubcategories(res.items || []))
      .catch(() => setSubcategories([]));
  }, [selectedCatId, token]);

  async function handleCreateCat(e: FormEvent) {
    e.preventDefault();
    if (!catName.trim() || !catCode.trim()) return toast('Name and Code are required', 'error');
    setSaving(true);
    try {
      await createDocCategory(token, { category_name: catName, category_code: catCode.toUpperCase() });
      toast('Category created', 'success');
      setCatName(''); 
      setCatCode('');
      await loadData();
    } catch { 
      toast('Failed to create category', 'error'); 
    } finally { 
      setSaving(false); 
    }
  }

  async function handleCreateSub(e: FormEvent) {
    e.preventDefault();
    if (!subName.trim() || !subCode.trim() || !selectedCatId) return toast('Select a category and fill fields', 'error');
    setSaving(true);
    try {
      await createDocSubcategory(token, { category_id: selectedCatId, subcategory_name: subName, subcategory_code: subCode.toUpperCase() });
      toast('Subcategory created', 'success');
      setSubName(''); 
      setSubCode('');
      const res = await listDocSubcategories(token, selectedCatId);
      setSubcategories(res.items || []);
    } catch { 
      toast('Failed to create subcategory', 'error'); 
    } finally { 
      setSaving(false); 
    }
  }

  return (
    <div className="panel" style={{ padding: '20px' }}>
      <h2>Document Categories (For Direct Uploads)</h2>
      <p style={{ color: '#666', marginBottom: '20px' }}>
        Define categories and subcategories here. Their <b>Codes</b> will be used to auto-generate filenames (e.g., <code>Finance_FIN_BUD_2026.pdf</code>).
      </p>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '30px' }}>
        {/* LEFT COLUMN: CATEGORIES */}
        <div>
          <h3>1. Categories</h3>
          <form onSubmit={handleCreateCat} style={{ display: 'flex', gap: '10px', marginBottom: '15px' }}>
            <input placeholder="Name (e.g. Finance)" value={catName} onChange={e => setCatName(e.target.value)} style={{ flex: 2 }} required />
            <input placeholder="Code (e.g. FIN)" value={catCode} onChange={e => setCatCode(e.target.value)} style={{ flex: 1 }} maxLength={10} required />
            <button className="button primary" type="submit" disabled={saving}>Add</button>
          </form>
          
          <div className="table-scroll">
            <table className="task-table" style={{ width: '100%' }}>
              <thead><tr><th>Name</th><th>Code</th></tr></thead>
              <tbody>
                {categories.map(c => (
                  <tr key={c.id} style={{ cursor: 'pointer', background: selectedCatId === c.id ? '#f0f9ff' : 'transparent' }} onClick={() => setSelectedCatId(c.id)}>
                    <td>{c.category_name}</td>
                    <td><b>{c.category_code}</b></td>
                  </tr>
                ))}
                {categories.length === 0 && <tr><td colSpan={2} style={{textAlign: 'center', color: '#888'}}>No categories yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>

        {/* RIGHT COLUMN: SUBCATEGORIES */}
        <div style={{ opacity: selectedCatId ? 1 : 0.5, pointerEvents: selectedCatId ? 'auto' : 'none' }}>
          <h3>2. Subcategories {selectedCatId && <span style={{fontSize: '0.8em', color: '#0056b3'}}>(For {categories.find(c => c.id === selectedCatId)?.category_name})</span>}</h3>
          <form onSubmit={handleCreateSub} style={{ display: 'flex', gap: '10px', marginBottom: '15px' }}>
            <input placeholder="Name (e.g. Budget)" value={subName} onChange={e => setSubName(e.target.value)} style={{ flex: 2 }} required />
            <input placeholder="Code (e.g. BUD)" value={subCode} onChange={e => setSubCode(e.target.value)} style={{ flex: 1 }} maxLength={10} required />
            <button className="button primary" type="submit" disabled={saving}>Add</button>
          </form>

          <div className="table-scroll">
            <table className="task-table" style={{ width: '100%' }}>
              <thead><tr><th>Name</th><th>Code</th></tr></thead>
              <tbody>
                {subcategories.map(s => (
                  <tr key={s.id}>
                    <td>{s.subcategory_name}</td>
                    <td><b>{s.subcategory_code}</b></td>
                  </tr>
                ))}
                {subcategories.length === 0 && <tr><td colSpan={2} style={{textAlign: 'center', color: '#888'}}>No subcategories yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}