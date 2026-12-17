from pathlib import Path
from tempfile import TemporaryDirectory
from importlib.metadata import distributions
from scripts.collect_runtime_licenses import _runtime_distributions,collect_notices
from unittest.mock import Mock
import sys, hashlib, json
actual=_runtime_distributions(distributions())
names=['pyside6','pyside6-addons','pyside6-essentials','shiboken6']
assert all(actual[n].version=='6.10.2' for n in names)
with TemporaryDirectory() as working:
    root=Path(working)/'Уведомления Qt'
    collect_notices(actual,root,python_license=Path(sys.base_prefix)/'LICENSE.txt')
    evidence=json.loads((root/'NOTICE_INDEX.json').read_bytes())['packaged_files']
    assert all(hashlib.sha256((root / r['path']).read_bytes()).hexdigest()==r['sha256'] for r in evidence)
    for name in names:
        print('METADATA',name,actual[name].metadata.get_all('License-File'),[str(f) for f in actual[name].files if 'license' in str(f).lower() and f.suffix.lower() in ('.txt','.md','')][:20])
    print('MISSING',json.loads((root/'NOTICE_INDEX.json').read_bytes())['components_without_notice_documents'])
    assert sum(r['component']=='qt' for r in evidence)==3
    print('NOTICE files',len(evidence),'verified')
    for item in names:
        real=actual[item]
        candidate=Mock(wraps=real)
        candidate.version="6.10.3"
        candidate.metadata=real.metadata
        candidate.files=real.files
        try:
            collect_notices({**actual,item:candidate},root.parent/item,python_license=Path(sys.base_prefix)/'LICENSE.txt')
        except ValueError as exc:
            assert str(exc)=="Review Qt notices for changed distribution: "+item,str(exc)
            print('REJECT',item,candidate.version)
        else:
            raise AssertionError(item)
    # The Linux wheels omit the commercial-reference notice that Windows declares.
    assert sys.platform=='linux'
    missing=json.loads((root/'NOTICE_INDEX.json').read_bytes())['components_without_notice_documents']
    for name in names:
        assert name in missing, name
        assert actual[name].metadata.get_all('License-File') is None, name
        assert not any('license' in str(f).lower() and f.suffix.lower() in ('.txt','.md','') for f in actual[name].files),name
        assert not any(r['component']==name for r in evidence),name
    print("NOTICE missing components explicitly accounted for, no distribution clearance")
