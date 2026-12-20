import { useState, useEffect, useCallback, type FormEvent } from 'react';
import type { ToastFn } from '../types';
import {
  listAllSubcategories,
  addSubcategory,
  deleteSubcategory,
  type SubcategoryItem,
} from '../services/adminMasterDataApi';
import {
  getMasterData,
  createMasterData,
  updateMasterData,
} from '../services/smartdmsApi';
import './MasterData.css';

type Row = Record<string, string | number | boolean | null | undefined>;

const CATEGORIES = [
  {
    name: 'Correspondence',
    tables: [
      { key: 'communication_types', label: 'Communication Types', fields: ['type_name', 'code'] },
      { key: 'delivery_modes', label: 'Delivery Modes', fields: ['mode_name'] },
      { key: 'sender_types', label: 'Sender Types', fields: ['type_name'] },
      { key: 'recipient_types', label: 'Recipient Types', fields: ['type_name'] },
      { key: 'reply_types', label: 'Reply Types', fields: ['type_name'] },
    ],
  },
  {
    name: 'Organization & Routing',
    tables: [
      { key: 'organization_units', label: 'Organization Units (Sections)', fields: ['unit_code', 'unit_name', 'unit_type', 'parent_unit_id'] },
      { key: 'subject_categories', label: 'Subject Categories', fields: ['category_name', 'section_id', 'parent_category_id', 'sort_order'] },
      { key: 'subject_subcategories', label: 'Subject Subcategories', fields: ['subcategory_name', 'category_id', 'description'] },
      { key: 'organizations', label: 'Organizations (Outside Bodies)', fields: ['organization_name', 'organization_code'] },
      { key: 'ranks', label: 'Ranks', fields: ['rank_name', 'rank_code', 'sort_order'] },
      { key: 'priority_levels', label: 'Priority Levels', fields: ['priority_name', 'sort_order'] },
    ],
  },
  {
    name: 'Security & Retention',
    tables: [
      { key: 'security_classifications', label: 'Security Classifications', fields: ['classification_name', 'sort_order'] },
      { key: 'retention_categories', label: 'Retention Categories', fields: ['category_code', 'category_name', 'retention_years'] },
    ],
  },
  {
    name: 'Drafts, Notes & Dispatch',
    tables: [
      { key: 'draft_natures', label: 'Draft Natures', fields: ['nature_name'] },
      { key: 'note_types', label: 'Note Types', fields: ['type_name'] },
      { key: 'dispatch_modes', label: 'Dispatch Modes', fields: ['mode_name'] },
      { key: 'workflow_actions', label: 'Workflow Actions', fields: ['action_name', 'action_code'] },
      { key: 'signature_methods', label: 'Signature Methods', fields: ['method_name'] },
    ],
  },
  {
    name: 'System & Configuration',
    tables: [
      { key: 'languages', label: 'Languages', fields: ['language_name', 'language_code'] },
      { key: 'tags', label: 'Tags', fields: ['tag_name', 'description'] },
      { key: 'document_types', label: 'Document Types', fields: ['extension', 'mime_type', 'is_allowed', 'max_size_bytes', 'requires_conversion'] },
    ],
  },
];

const FIELD_TYPES: Record<string, string> = {
  is_active: 'checkbox',
  is_allowed: 'checkbox',
  requires_conversion: 'checkbox',
  sort_order: 'number',
  retention_years: 'number',
  max_size_bytes: 'number',
};

const FIELD_OPTIONS: Record<string, string[]> = {
  unit_type: ['MINISTRY', 'DIVISION', 'DEPARTMENT', 'SECTION', 'UNIT'],
};

const FK_SOURCES: Record<string, { table: string; label: string; params?: Record<string, string> }> = {
  category_id: { table: 'subject_categories', label: 'category_name' },
  parent_category_id: { table: 'subject_categories', label: 'category_name' },
  parent_unit_id: { table: 'organization_units', label: 'unit_name' },
  section_id: { table: 'organization_units', label: 'unit_name', params: { unit_type: 'SECTION' } },
};

const CODE3_SOURCE: Record<string, string> = {
  organization_units: 'unit_name',
  subject_categories: 'category_name',
  subject_subcategories: 'subcategory_name',
};

const code3 = (v: unknown) => String(v ?? '').replace(/[^A-Za-z0-9]/g, '').slice(0, 3).toUpperCase();

export function MasterData({ token, toast }: { token: string; toast: ToastFn }) {
  const [activeCategory, setActiveCategory] = useState(CATEGORIES[0].name);
  const [activeTable, setActiveTable] = useState(CATEGORIES[0].tables[0].key);
  const [data, setData] = useState<Row[]>([]);
  const [loading, setLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Row | null>(null);
  const [formData, setFormData] = useState<Row>({});
  const [refData, setRefData] = useState<Record<string, Row[]>>({});

  // Subcategory-specific state
  const [subcategories, setSubcategories] = useState<SubcategoryItem[]>([]);
  const [categories, setCategories] = useState<Row[]>([]);
  const [sections, setSections] = useState<Row[]>([]);
  const [subcatSectionId, setSubcatSectionId] = useState('');
  const [subcatCategoryId, setSubcatCategoryId] = useState('');
  const [subcatName, setSubcatName] = useState('');
  const [subcatDesc, setSubcatDesc] = useState('');
  const [subcatBusy, setSubcatBusy] = useState(false);

  const currentCategory = CATEGORIES.find(c => c.name === activeCategory) ?? CATEGORIES[0];
  const currentTableConfig = currentCategory.tables.find(t => t.key === activeTable) ?? currentCategory.tables[0];
  const codeField = CODE3_SOURCE[activeTable];

  const filteredCategories = subcatSectionId
    ? categories.filter(c => String(c.section_id ?? '') === subcatSectionId)
    : categories;

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getMasterData(token, activeTable);
      setData((res.items ?? []) as unknown as Row[]);
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Failed to load data', 'error');
      setData([]);
    } finally {
      setLoading(false);
    }
  }, [token, activeTable, toast]);

  useEffect(() => {
    void Promise.resolve().then(loadData);
  }, [loadData]);

  // Load sections for subcategory form
  useEffect(() => {
    getMasterData(token, 'organization_units', { unit_type: 'SECTION' })
      .then(res => setSections((res.items ?? []) as unknown as Row[]))
      .catch(() => setSections([]));
  }, [token]);

  // Load subcategories when viewing that table
  useEffect(() => {
    if (activeTable !== 'subject_subcategories') return;
    listAllSubcategories()
      .then(result => setSubcategories(result.items ?? []))
      .catch(() => setSubcategories([]));
    getMasterData(token, 'subject_categories')
      .then(res => setCategories((res.items ?? []) as unknown as Row[]))
      .catch(() => setCategories([]));
  }, [activeTable, token]);

  const loadRefs = useCallback(async (fields: string[]) => {
    const needed = fields.filter(f => FK_SOURCES[f]);
    if (needed.length === 0) return;
    const tables = Array.from(new Set(needed.map(f => FK_SOURCES[f].table)));
    const results = await Promise.all(tables.map(async t => {
      const firstField = needed.find(f => FK_SOURCES[f].table === t);
      const params = firstField ? FK_SOURCES[firstField].params ?? {} : {};
      try {
        const res = await getMasterData(token, t, params);
        return { table: t, items: (res.items ?? []) as unknown as Row[] };
      } catch {
        return { table: t, items: [] as Row[] };
      }
    }));
    const next: Record<string, Row[]> = {};
    for (const r of results) next[r.table] = r.items;
    setRefData(next);
  }, [token]);

  const openAdd = () => {
    setEditingItem(null);
    const initial: Row = { is_active: true };
    currentTableConfig.fields.forEach(f => {
      initial[f] = FIELD_TYPES[f] === 'checkbox' ? true : '';
    });
    setFormData(initial);
    void loadRefs(currentTableConfig.fields);
    setModalOpen(true);
  };

  const openEdit = (item: Row) => {
    setEditingItem(item);
    const initial: Row = { is_active: item.is_active };
    currentTableConfig.fields.forEach(f => { initial[f] = item[f] ?? ''; });
    setFormData(initial);
    void loadRefs(currentTableConfig.fields);
    setModalOpen(true);
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    for (const f of currentTableConfig.fields) {
      if (FIELD_TYPES[f] === 'checkbox' || FIELD_TYPES[f] === 'number') continue;
      if (f.startsWith('parent_')) continue;
      const val = formData[f];
      if (val === undefined || val === null || String(val).trim() === '') {
        toast(`Field '${f.replace(/_/g, ' ')}' cannot be empty.`, 'error');
        return;
      }
    }
    const payload: Record<string, unknown> = { is_active: Boolean(formData.is_active) };
    for (const f of currentTableConfig.fields) {
      const value = formData[f];
      if (value === null || value === undefined || value === '') continue;
      payload[f] = typeof value === 'string' ? value.trim() : value;
    }
    try {
      if (editingItem) {
        await updateMasterData(token, activeTable, String(editingItem.id), payload);
        toast('Record updated successfully', 'success');
      } else {
        await createMasterData(token, activeTable, payload);
        toast('Record created successfully', 'success');
      }
      setModalOpen(false);
      await loadData();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Save failed', 'error');
    }
  };

  const toggleActive = async (item: Row) => {
    try {
      await updateMasterData(token, activeTable, String(item.id), { is_active: !item.is_active });
      toast('Status updated', 'success');
      await loadData();
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Update failed', 'error');
    }
  };

  const handleAddSubcategory = async () => {
    if (!subcatCategoryId || !subcatName.trim()) {
      toast('Select a category and enter a subcategory name', 'error');
      return;
    }
    setSubcatBusy(true);
    try {
      await addSubcategory({
        category_id: subcatCategoryId,
        subcategory_name: subcatName.trim(),
        description: subcatDesc.trim() || undefined,
      });
      toast('Subcategory added successfully', 'success');
      setSubcatName('');
      setSubcatDesc('');
      const result = await listAllSubcategories();
      setSubcategories(result.items ?? []);
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Failed to add subcategory', 'error');
    } finally {
      setSubcatBusy(false);
    }
  };

  const handleDeleteSubcategory = async (id: string, name: string) => {
    if (!confirm(`Deactivate subcategory "${name}"? Office files already using it keep their reference.`)) return;
    try {
      await deleteSubcategory(id);
      toast('Subcategory deactivated', 'success');
      const result = await listAllSubcategories();
      setSubcategories(result.items ?? []);
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Failed to remove subcategory', 'error');
    }
  };

  const renderField = (f: string) => {
    if (FIELD_TYPES[f] === 'checkbox') {
      return <input type="checkbox" checked={!!formData[f]} onChange={e => setFormData({ ...formData, [f]: e.target.checked })} />;
    }
    if (FIELD_TYPES[f] === 'number') {
      return <input type="number" value={String(formData[f] ?? '')} onChange={e => setFormData({ ...formData, [f]: e.target.value ? Number(e.target.value) : null })} />;
    }
    if (FIELD_OPTIONS[f]) {
      return (
        <select value={String(formData[f] ?? '')} onChange={e => setFormData({ ...formData, [f]: e.target.value })}
          style={{ width: '100%', padding: '0.5rem', borderRadius: 6, border: '1px solid #cbd5e1' }}>
          <option value="">— Select —</option>
          {FIELD_OPTIONS[f].map(o => <option key={o} value={o}>{o}</option>)}
        </select>
      );
    }
    if (FK_SOURCES[f]) {
      const src = FK_SOURCES[f];
      const items = refData[src.table] ?? [];
      return (
        <select value={String(formData[f] ?? '')} onChange={e => setFormData({ ...formData, [f]: e.target.value })}
          style={{ width: '100%', padding: '0.5rem', borderRadius: 6, border: '1px solid #cbd5e1' }}>
          <option value="">— None —</option>
          {items.map(it => (
            <option key={String(it.id)} value={String(it.id)}>
              {String(it[src.label] ?? it.name ?? it.id)}
            </option>
          ))}
        </select>
      );
    }
    return <input type="text" value={String(formData[f] ?? '')} onChange={e => setFormData({ ...formData, [f]: e.target.value })} />;
  };

  return (
    <div className="md-page">
      <div className="md-sidebar">
        {CATEGORIES.map(cat => (
          <div key={cat.name} className="md-cat">
            <div className="md-cat-title" onClick={() => { setActiveCategory(cat.name); setActiveTable(cat.tables[0].key); }}>
              {cat.name}
            </div>
            {activeCategory === cat.name && cat.tables.map(tbl => (
              <div key={tbl.key} className={`md-tbl ${activeTable === tbl.key ? 'active' : ''}`}
                onClick={() => { setActiveCategory(cat.name); setActiveTable(tbl.key); }}>
                {tbl.label}
              </div>
            ))}
          </div>
        ))}
      </div>

      <div className="md-main">
        <div className="md-header">
          <h2>{currentTableConfig.label}</h2>
          {activeTable !== 'subject_subcategories' && (
            <button className="md-btn primary" onClick={openAdd}>+ Add New</button>
          )}
        </div>

        {codeField && (
          <div className="md-panel" style={{ marginBottom: '1rem', padding: '0.75rem 1rem', background: '#f0f6ff', borderRadius: 8, fontSize: '0.85rem', color: '#3e6fa9' }}>
            The <b>CODE</b> column shows the 3 letters the system will use in office-file numbers
            (e.g. Establishment → <b>EST</b>, Recruitment → <b>REC</b>, Transfer → <b>TRA</b> → <code>EST-REC-TRA-005</code>).
          </div>
        )}

        {activeTable === 'subject_subcategories' && (
          <div className="md-panel" style={{ marginBottom: '1.5rem', padding: '1rem', background: '#f8f9fa', borderRadius: 8 }}>
            <h3 style={{ margin: '0 0 1rem 0' }}>Add New Subcategory</h3>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'flex-end' }}>
              <div style={{ flex: 1, minWidth: 180 }}>
                <label style={{ display: 'block', marginBottom: '0.25rem', fontWeight: 500 }}>Section *</label>
                <select value={subcatSectionId}
                  onChange={e => { setSubcatSectionId(e.target.value); setSubcatCategoryId(''); }}
                  style={{ width: '100%', padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd' }}>
                  <option value="">— Select section —</option>
                  {sections.map(s => (
                    <option key={String(s.id)} value={String(s.id)}>{String(s.unit_name ?? s.name)}</option>
                  ))}
                </select>
              </div>
              <div style={{ flex: 1, minWidth: 200 }}>
                <label style={{ display: 'block', marginBottom: '0.25rem', fontWeight: 500 }}>Select Category *</label>
                <select value={subcatCategoryId} onChange={e => setSubcatCategoryId(e.target.value)}
                  disabled={!subcatSectionId}
                  style={{ width: '100%', padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd' }}>
                  <option value="">{subcatSectionId ? '— Select category —' : '— Select section first —'}</option>
                  {filteredCategories.map(cat => (
                    <option key={String(cat.id)} value={String(cat.id)}>{String(cat.category_name ?? cat.name)}</option>
                  ))}
                </select>
              </div>
              <div style={{ flex: 1, minWidth: 200 }}>
                <label style={{ display: 'block', marginBottom: '0.25rem', fontWeight: 500 }}>Subcategory Name *</label>
                <input type="text" value={subcatName} onChange={e => setSubcatName(e.target.value)}
                  placeholder="e.g. Transfer" style={{ width: '100%', padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd' }} />
              </div>
              <div style={{ flex: 1, minWidth: 200 }}>
                <label style={{ display: 'block', marginBottom: '0.25rem', fontWeight: 500 }}>Description (optional)</label>
                <input type="text" value={subcatDesc} onChange={e => setSubcatDesc(e.target.value)}
                  placeholder="Optional description" style={{ width: '100%', padding: '0.5rem', borderRadius: 4, border: '1px solid #ddd' }} />
              </div>
              <button className="md-btn primary" disabled={subcatBusy || !subcatCategoryId || !subcatName.trim()}
                onClick={handleAddSubcategory} style={{ padding: '0.5rem 1rem' }}>
                {subcatBusy ? 'Adding…' : '+ Add Subcategory'}
              </button>
            </div>
          </div>
        )}

        <div className="md-table-wrap">
          {loading ? <div className="md-loading">Loading records...</div> : (
            <table className="md-table">
              <thead>
                <tr>
                  {activeTable === 'subject_subcategories' ? (
                    <>
                      <th>SECTION</th><th>CATEGORY</th><th>SUBCATEGORY NAME</th><th>CODE</th><th>DESCRIPTION</th><th>STATUS</th><th>ACTIONS</th>
                    </>
                  ) : (
                    <>
                      {currentTableConfig.fields.map(f => <th key={f}>{f.replace(/_/g, ' ').toUpperCase()}</th>)}
                      {codeField && <th>CODE</th>}
                      <th>STATUS</th><th>ACTIONS</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {activeTable === 'subject_subcategories' ? (
                  subcategories.length === 0 ? (
                    <tr><td colSpan={7} className="md-empty">No subcategories found. Use the form above to add them.</td></tr>
                  ) : subcategories.map(sub => (
                    <tr key={sub.id} className={!sub.is_active ? 'inactive' : ''}>
                      <td>{sub.section_name ?? '—'}</td>
                      <td><strong>{sub.parent_category_name}</strong></td>
                      <td>{sub.subcategory_name}</td>
                      <td><b>{code3(sub.subcategory_name) || '—'}</b></td>
                      <td>{sub.description || '—'}</td>
                      <td><span className={`md-status ${sub.is_active ? 'active' : 'inactive'}`}>{sub.is_active ? 'Active' : 'Inactive'}</span></td>
                      <td>
                        <button className="md-link" style={{ color: '#dc3545' }}
                          onClick={() => handleDeleteSubcategory(sub.id, sub.subcategory_name)}>Deactivate</button>
                      </td>
                    </tr>
                  ))
                ) : (
                  data.length === 0 ? (
                    <tr><td colSpan={currentTableConfig.fields.length + (codeField ? 3 : 2)} className="md-empty">
                      No records found. Click "+ Add New" to create one.
                    </td></tr>
                  ) : data.map(item => (
                    <tr key={String(item.id)} className={!item.is_active ? 'inactive' : ''}>
                      {currentTableConfig.fields.map(f => (
                        <td key={f}>
                          {FIELD_TYPES[f] === 'checkbox'
                            ? (item[f] ? 'Yes' : 'No')
                            : FK_SOURCES[f]
                              ? ((refData[FK_SOURCES[f].table] ?? []).find(r => String(r.id) === String(item[f]))?.[FK_SOURCES[f].label] ?? '—')
                              : (item[f] ?? '—')}
                        </td>
                      ))}
                      {codeField && <td><b>{code3(item[codeField]) || '—'}</b></td>}
                      <td>
                        <button className={`md-status ${item.is_active ? 'active' : 'inactive'}`} onClick={() => toggleActive(item)}>
                          {item.is_active ? 'Active' : 'Inactive'}
                        </button>
                      </td>
                      <td><button className="md-link" onClick={() => openEdit(item)}>Edit</button></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {modalOpen && (
        <div className="md-modal-overlay" onClick={() => setModalOpen(false)}>
          <div className="md-modal" onClick={e => e.stopPropagation()}>
            <h3>{editingItem ? 'Edit' : 'Add'} {currentTableConfig.label}</h3>
            <form onSubmit={handleSave}>
              {currentTableConfig.fields.map(f => (
                <div key={f} className="md-field">
                  <label>{f.replace(/_/g, ' ')}</label>
                  {renderField(f)}
                  {f === 'unit_type' && <small style={{ color: '#64748b' }}>Sections must be SECTION. Posts belong in Organization → Posts.</small>}
                </div>
              ))}
              <div className="md-field">
                <label>Is Active</label>
                <input type="checkbox" checked={!!formData.is_active} onChange={e => setFormData({ ...formData, is_active: e.target.checked })} />
              </div>
              <div className="md-modal-footer">
                <button type="button" className="md-btn" onClick={() => setModalOpen(false)}>Cancel</button>
                <button type="submit" className="md-btn primary">Save Record</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}