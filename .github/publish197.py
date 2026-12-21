"""One-off publication from the already-public, hash-verified Windows package."""
import hashlib,io,json,os,subprocess,sys,urllib.request,urllib.error,urllib.parse,zipfile
from pathlib import Path
PACKAGE='Jugement_TRAPS_0.159_Windows_x64.zip';PACKAGE_SHA='9ebadb569ccd6863589de810d5f568a7442a9530c2daa3e307e1add703a3f39e'
APK='TRAPS_2.0_APK197.apk';APK_SHA='7dcc5f33f74b58b3c9b97a8304f348f4beea62cbd459d52814ffc936bd6971c3';APK_BYTES=3190443
sha=lambda b:hashlib.sha256(b).hexdigest()
def extract_apk(raw):
 if len(raw)!=43017146 or sha(raw)!=PACKAGE_SHA:raise ValueError('Paquet public159 different du fichier valide')
 with zipfile.ZipFile(io.BytesIO(raw))as outer,zipfile.ZipFile(io.BytesIO(outer.read('JA/programme.zip')))as inner:
  apk=inner.read('Programme/TRAPS_2.0.apk');meta=json.loads(inner.read('Programme/traps-update.json'))
  if len(apk)!=APK_BYTES or sha(apk)!=APK_SHA or meta['build']!=197 or meta['sha256']!=APK_SHA:raise ValueError('APK197 differente du fichier valide')
 return apk
class Github:
 def __init__(self):
  repo=os.environ['GITHUB_REPOSITORY']
  if repo!='sdebliquy35-source/TRAPS-distribution':raise ValueError('Autre destination refusee')
  self.repo=repo;self.api='https://api.github.com/repos/'+repo;self.token=os.environ['GITHUB_TOKEN']
 def request(self,path,method='GET',data=None):
  headers={'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json','User-Agent':'TRAPS-publication197'}
  if data is not None:data=json.dumps(data).encode();headers['Content-Type']='application/json'
  with urllib.request.urlopen(urllib.request.Request(self.api+path,data=data,method=method,headers=headers),timeout=60)as r:return json.load(r)
 def upload(self,url,name,raw):
  expected='https://uploads.github.com/repos/'+self.repo+'/releases/'
  if not url.startswith(expected):raise ValueError('Destination de fichier refusee')
  url=url.split('{',1)[0]+'?name='+urllib.parse.quote(name,safe='')
  headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/octet-stream','User-Agent':'TRAPS-publication197'}
  with urllib.request.urlopen(urllib.request.Request(url,data=raw,method='POST',headers=headers),timeout=120)as r:result=json.load(r)
  if result['size']!=len(raw)or result.get('digest')!='sha256:'+sha(raw):raise ValueError('Empreinte du fichier televerse differente')
  return result
 def release(self,tag):
  try:return self.request('/releases/tags/'+tag)
  except urllib.error.HTTPError as error:
   if error.code!=404:raise
   return None
def main():
 github=Github();tag='traps-197';release=github.release(tag)
 if release is not None and not release['draft']:
  assert {x['name']for x in release['assets']}=={APK,'release.json','SHA256SUMS.txt'}
  apk=next(x for x in release['assets']if x['name']==APK);assert apk['size']==APK_BYTES and apk['digest']=='sha256:'+APK_SHA
  print('APK197 deja publiee et identique');return
 desktop=github.release('jugement-159');assert desktop and not desktop['draft']and not desktop['prerelease']
 asset=next(x for x in desktop['assets']if x['name']==PACKAGE);assert asset['digest']=='sha256:'+PACKAGE_SHA
 # Public download uses no Authorization header, including across redirects.
 with urllib.request.urlopen(urllib.request.Request(asset['browser_download_url'],headers={'User-Agent':'TRAPS-publication197'}),timeout=120)as r:apk=extract_apk(r.read())
 metadata=dict(app='traps',version='2.0.0-197',build=197,platform='android',file=APK,bytes=len(apk),sha256=APK_SHA)
 artifacts={APK:apk,'release.json':(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n').encode(),'SHA256SUMS.txt':(APK_SHA+'  '+APK+'\n').encode()}
 body=Path('.github/notes-traps197.md').read_text()
 if release is None:release=github.request('/releases','POST',dict(tag_name=tag,target_commitish='main',name='TRAPS 2.0 — APK197 · JA, Gestionnaire et conversations',body=body,draft=True,prerelease=False,make_latest='false'))
 assert release['draft']and release['tag_name']==tag
 for name,raw in artifacts.items():
  present=[x for x in release['assets']if x['name']==name];assert len(present)<=1
  if present:assert present[0]['size']==len(raw)and present[0]['digest']=='sha256:'+sha(raw)
  else:github.upload(release['upload_url'],name,raw)
 checked=github.request('/releases/'+str(release['id']));assert {x['name']for x in checked['assets']}==set(artifacts)
 for a in checked['assets']:assert a['size']==len(artifacts[a['name']])and a['digest']=='sha256:'+sha(artifacts[a['name']])
 out=github.request('/releases/'+str(release['id']),'PATCH',dict(draft=False,prerelease=False,make_latest='false'));assert not out['draft']and out['tag_name']==tag
 print('APK197 publiee : '+out['html_url'])
if __name__=='__main__':
 main()
 subprocess.run([sys.executable,'.github/catalog.py'],check=True)
