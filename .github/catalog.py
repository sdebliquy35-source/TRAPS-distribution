"""Release metadata only. No private repository, user data or application source is read."""
import json,os,re,urllib.request,urllib.error,urllib.parse,base64,hashlib
from pathlib import Path
REPO=os.environ['GITHUB_REPOSITORY'];API='https://api.github.com/repos/'+REPO
HEADERS={'Cache-Control':'no-cache','Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],'Accept':'application/vnd.github+json','User-Agent':'TRAPS-distribution'}
def request(path,method='GET',data=None,accept=None):
    h=dict(HEADERS)
    if accept:h['Accept']=accept
    if data is not None:data=json.dumps(data).encode();h['Content-Type']='application/json'
    with urllib.request.urlopen(urllib.request.Request(API+path,data=data,method=method,headers=h),timeout=30) as r:
        raw=r.read()
        if r.status==204:return None
        return raw if accept=='application/octet-stream' else json.loads(raw)
def stale_releases(releases,catalog):
    """Only superseded published TRAPS/Jugement versions, after both new catalogs exist."""
    applications=catalog.get('applications',{})
    if (applications.get('jugement',{}).get('latest')or {}).get('build',0)<159 or (applications.get('traps',{}).get('latest')or {}).get('build',0)<197:return []
    selected=[]
    for app in ('jugement','traps'):
        kept=applications.get(app,{}).get('releases',[])
        if len(kept)!=10:continue
        floor=min(x['build']for x in kept);tags={app+'-'+str(x['build'])for x in kept}
        for release in releases:
            tag=release.get('tag_name','');match=re.fullmatch(app+r'-([1-9][0-9]*)',tag)
            if not match or release.get('draft')or tag in tags or int(match[1])>=floor:continue
            if type(release.get('id'))is not int:raise ValueError('Release sans identifiant certain')
            selected.append((release['id'],tag))
    return selected

# Read the current catalogue from the branch, not from the triggering tag.
current=request('/contents/catalog.json')
current_bytes=base64.b64decode(current['content'])
current_catalog=json.loads(current_bytes)
try:
    current_v2=request('/contents/catalog-v2.json')
except urllib.error.HTTPError as error:
    if error.code!=404:raise
    current_v2=None
current_catalogs=[current_catalog]
if current_v2:current_catalogs.append(json.loads(base64.b64decode(current_v2['content'])))
releases=[];page=1
while True:
    batch=request('/releases?per_page=100&page='+str(page));releases+=batch
    if len(batch)<100:break
    page+=1
# A release can be public by tag before it appears in the list endpoint.
# Confirm the current catalogue and triggering release directly, so a delayed
# list response cannot silently replace a new release with an older one.
by_tag={r['tag_name']:r for r in releases}
required=set()
for previous in current_catalogs:
    for app,value in previous.get('applications',{}).items():
        if app not in ('traps','jugement','wifi'):continue
        for entry in [value.get('latest'),*value.get('releases',[])]:
            if isinstance(entry,dict) and type(entry.get('build')) is int and entry['build']>0:
                required.add(app+'-'+str(entry['build']))
# Keep the repair entry reachable for clients whose old updater cannot repair itself.
required.add('jugement-128')
event_path=os.environ.get('GITHUB_EVENT_PATH')
if event_path:
    event=json.loads(Path(event_path).read_text(encoding='utf-8'))
    triggering=event.get('release') or {}
    tag=triggering.get('tag_name','')
    if re.fullmatch(r'(traps|jugement|wifi)-[1-9][0-9]*',tag):
        required.add(tag)
try:
    latest=request('/releases/latest')
except urllib.error.HTTPError as error:
    if error.code!=404:raise
else:
    by_tag[latest['tag_name']]=latest
    required.add(latest['tag_name'])
for tag in sorted(required):
    try:
        release=request('/releases/tags/'+urllib.parse.quote(tag,safe=''))
    except urllib.error.HTTPError as error:
        if error.code!=404:raise
        # A confirmed deletion is different from absence in a delayed list.
        by_tag.pop(tag,None)
    else:
        if release.get('tag_name')!=tag:raise ValueError('Réponse de version inattendue')
        by_tag[tag]=release
releases=list(by_tag.values())
apps={'traps':[],'jugement':[],'wifi':[]};known=[]
for r in releases:
    if r.get('draft') or r.get('prerelease'):continue
    metadata=next((a for a in r['assets'] if a['name']=='release.json'),None)
    if not metadata:continue
    value=json.loads(request('/releases/assets/'+str(metadata['id']),accept='application/octet-stream'))
    app=value.get('app');build=value.get('build');name=value.get('file','');sha=value.get('sha256','')
    if app not in apps or type(build)is not int or build<=0 or not re.fullmatch('[a-f0-9]{64}',sha):raise ValueError('Métadonnées de version invalides')
    allowed = r'[A-Za-z0-9_.-]+\.(exe|zip)' if app=='jugement' else r'[A-Za-z0-9_.-]+\.apk'
    if not re.fullmatch(allowed,name):raise ValueError('Nom de téléchargement invalide')
    if name.endswith('.zip') and 'installerProtocol' in value:raise ValueError('Un ZIP exige une installation manuelle')
    asset=next(a for a in r['assets'] if a['name']==name)
    digest=asset.get('digest')
    if digest and digest!='sha256:'+sha:raise ValueError('Empreinte différente du fichier GitHub')
    expected={'traps':'traps-','jugement':'jugement-','wifi':'wifi-'}[app]+str(build)
    if r['tag_name']!=expected:raise ValueError('Tag et version différents')
    entry=dict(build=build,version=value['version'],url=asset['browser_download_url'],page=r['html_url'],sha256=sha,bytes=asset['size'],_release=r['id'])
    if app=='jugement' and 'installerProtocol' in value:
        if type(value['installerProtocol'])is not int or value['installerProtocol']!=1 or not re.fullmatch('[a-f0-9]{64}',value.get('licenseSha256','')):raise ValueError('Protocole ou licence de mise à jour invalide')
        entry.update(installerProtocol=1,licenseSha256=value['licenseSha256'])
    if 'browserInstallerProtocol' in value:
        if app!='jugement' or not name.endswith('.zip') or type(value['browserInstallerProtocol'])is not int or value['browserInstallerProtocol']!=1 or not re.fullmatch('[a-f0-9]{64}',value.get('licenseSha256','')):raise ValueError('Protocole navigateur ou licence invalide')
        entry.update(browserInstallerProtocol=1,licenseSha256=value['licenseSha256'])
    if 'browserPatchProtocol' in value:
        if type(value['browserPatchProtocol'])is not int or value['browserPatchProtocol']!=1 or entry.get('browserInstallerProtocol')!=1:raise ValueError('Protocole de correctif invalide')
        patches=value.get('patches')
        if not isinstance(patches,list) or not 1<=len(patches)<=16:raise ValueError('Correctifs invalides')
        selected=[];identities=set()
        for patch in patches:
            if not isinstance(patch,dict) or patch.get('role')not in ('server','ja') or type(patch.get('baseBuild'))is not int or not 0<patch['baseBuild']<build:raise ValueError('Base de correctif invalide')
            if not isinstance(patch.get('baseVersion'),str) or not 0<len(patch['baseVersion'])<=60:raise ValueError('Version de base invalide')
            for key in ('sha256','baseManifestSha256','targetManifestSha256'):
                if not isinstance(patch.get(key),str) or not re.fullmatch('[a-f0-9]{64}',patch[key]):raise ValueError('Empreinte de correctif invalide')
            filename=patch.get('file','')
            if not re.fullmatch(r'[A-Za-z0-9_.-]+\.zip',filename) or filename==name:raise ValueError('Fichier de correctif invalide')
            files=[a for a in r['assets']if a['name']==filename]
            if len(files)!=1:raise ValueError('Asset de correctif absent ou dupliqué')
            item=files[0]
            if item.get('digest')and item['digest']!='sha256:'+patch['sha256']:raise ValueError('Correctif GitHub différent')
            if type(patch.get('bytes'))is not int or not 0<patch['bytes']<=512*1024*1024 or item['size']!=patch['bytes']:raise ValueError('Taille de correctif différente')
            identity=(patch['role'],patch['baseBuild'],patch['baseManifestSha256'])
            if identity in identities:raise ValueError('Correctif dupliqué')
            identities.add(identity)
            selected.append(dict({k:patch[k]for k in ('role','baseBuild','baseVersion','baseManifestSha256','targetManifestSha256','sha256','bytes')},url=item['browser_download_url']))
        entry.update(browserPatchProtocol=1,patches=selected)
    elif 'patches'in value:raise ValueError('Protocole de correctif absent')
    apps[app].append(entry)
# Publish a catalogue with ten entries first, before removing any superseded downloads.
catalog={'schema':1,'applications':{}}
old=[]
for app,items in apps.items():
    items.sort(key=lambda x:x['build'],reverse=True)
    if len({x['build'] for x in items})!=len(items):raise ValueError('Versions dupliquées')
    old+=items[10:];kept=[{k:v for k,v in x.items() if k!='_release'} for x in items[:10]]
    catalog['applications'][app]={'latest':kept[0] if kept else None,'releases':kept}
def publish_catalog(path,value,previous,message):
    content=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    if previous and base64.b64decode(previous['content'])==content:return
    body=dict(message=message,content=base64.b64encode(content).decode())
    if previous:body['sha']=previous['sha']
    request('/contents/'+path,'PUT',body)
# Corrected clients read this channel. Protocol1 continues to mean the same
# verified package transaction; no race protocol or outgoing transmission changes.
publish_catalog('catalog-v2.json',catalog,current_v2,'Actualise les versions pour les assistants corriges')
legacy=json.loads(json.dumps(catalog))
repair=[{k:v for k,v in x.items() if k!='_release'} for x in apps['jugement']][:10]
for entry in repair:
    entry.pop('browserInstallerProtocol',None)
    entry.pop('installerProtocol',None)
    entry.pop('browserPatchProtocol',None)
    entry.pop('patches',None)
    # Old clients cannot display new remote guidance. Their existing manual
    # link opens the release instructions before the operator downloads its ZIP.
    if entry['build']>=128:entry['url']=entry['page']
legacy['applications']['jugement']={'latest':repair[0] if repair else None,'releases':repair}
publish_catalog('catalog.json',legacy,current,'Oriente les anciens assistants vers la migration guidee')
# Both verified catalogues are public before removing superseded installers.
# Retain all source tags and all drafts; Wi-Fi and newer test versions stay intact.
for release_id,tag in stale_releases(releases,catalog):
    current=request('/releases/'+str(release_id))
    if current.get('tag_name')!=tag or current.get('draft'):raise ValueError('La release a change depuis le bilan')
    request('/releases/'+str(release_id),'DELETE')
    print('Ancienne release retiree : '+tag)
print('Catalogues et dix versions stables par application actualises ; sources et donnees privees conservees.')
