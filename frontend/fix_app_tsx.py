import re

p = 'src/App.tsx'
with open(p, encoding='utf-8') as f:
    t = f.read()

# Remove loadingDocs state
t = t.replace('  const [loadingDocs, setLoadingDocs] = useState(false);\n', '')

# Remove setLoadingDocs calls
t = t.replace('setLoadingDocs(true); ', '')
t = t.replace('setLoadingDocs(false); ', '')

# Remove handleUpload function (regex to match the whole function)
t = re.sub(
    r'  const handleUpload = async \(file: File, metadata: \{[^}]+\}\) => \{[\s\S]*?await refreshDocuments\(token\);\s*\};\n',
    '',
    t
)

with open(p, 'w', encoding='utf-8') as f:
    f.write(t)
print('App.tsx patched.')
