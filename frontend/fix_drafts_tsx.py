import re

p = 'src/pages/Drafts.tsx'
with open(p, encoding='utf-8') as f:
    t = f.read()

# Remove unused listReceiptMaster import
t = t.replace('import { listReceiptMaster } from "../services/dak/receiptsApi";\n', '')

# Add recipients to Draft interface
t = t.replace(
    'communication_type_name?: string;\n}',
    'communication_type_name?: string;\n  recipients?: any[];\n}'
)

with open(p, 'w', encoding='utf-8') as f:
    f.write(t)
print('Drafts.tsx patched.')
