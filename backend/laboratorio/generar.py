"""Ejecutar offline con Python + scikit-learn y JDK 17 o superior."""
import os, csv, json, re, shutil, subprocess
from pathlib import Path
from sklearn.feature_extraction import DictVectorizer
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import confusion_matrix

root=Path(__file__).resolve().parent
os.chdir(root)
build=root/'build'
build.mkdir(exist_ok=True)
compiler=shutil.which('javac')
if not compiler:
    compiler=next((Path.home()/'.vscode/extensions').glob('redhat.java*/jre/*/bin/javac.exe'),None)
if not compiler:
    raise SystemExit('Se necesita javac en PATH o el JDK de VS Code')
java=Path(compiler).with_name('java'+Path(compiler).suffix)
cp=os.pathsep.join(['build','lib/*'])
def run(name,*args):
    data=subprocess.check_output([java,'-Xss8m','-Duser.language=en','-Dstdout.encoding=UTF-8','-cp',cp,name,*args],encoding='utf8')
    (build/(name+'.txt')).write_text(data,encoding='utf8')
    return data

weka=any((root/'lib').glob('weka*.jar'))
files=[str(f) for f in Path('src').glob('*.java') if weka or f.name not in ('ConWeka.java','Historial.java','EntrenarPropio.java')]
subprocess.run([compiler,'-encoding','UTF-8','-cp',cp,'-d','build',*files],check=True)
run('GeneradorEventos','3000','eventos_cruce.csv')
rec=run('Recursividad')
cart=run('ArbolDecision')
run('Evaluar')
def read(path):
    with open(path,encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))
data={r['id']:r for r in read('eventos_cruce.csv')}
parts=read('build/particion.csv')
rows=[dict(data[p['id']],placa_oculta=p['placa_oculta']) for p in parts]
cut=sum(not p['cart'] for p in parts)
features='hora iluminacion tipo_objeto ocupantes casco_peaton placa placa_oculta agresion gesto_arma velocidad_kmh permanencia_seg pasadas_30min'.split()
def feature(r):
    def parse(value):
        try:return float(value)
        except ValueError:return value
    return {k:parse(r[k]) for k in features}
v=DictVectorizer()
labels=[r['nivel_riesgo'] for r in rows]
model=DecisionTreeClassifier(criterion='gini',max_depth=5,min_samples_split=10,min_samples_leaf=5,random_state=42)
model.fit(v.fit_transform(map(feature,rows[:cut])),labels[:cut])
classes=['NORMAL','SOSPECHOSO','ALERTA']
def metrics(pred):
    mat=confusion_matrix(labels[cut:],pred,labels=classes)
    return dict(accuracy=round(100*mat.trace()/mat.sum(),1),recall=round(100*mat[2,2]/mat[2].sum(),1),matrix=mat.tolist())
result=dict(train=cut,test=len(rows)-cut,models={
    'Java · CART':metrics([p['cart'] for p in parts[cut:]]),
    'Python · scikit-learn':metrics(model.predict(v.transform(map(feature,rows[cut:]))))},
    depths=[list(map(float,m)) for m in re.findall(r'^\s*(\d+)\s+([\d.]+) %\s+([\d.]+) %\s+(\d+)',cart,re.M)],
    interval=int(re.search(r'21:00:00: (\d+)',rec).group(1)),weka=None)
if weka:
    output=run('ConWeka')
    result['weka']=float(re.search(r'Correctly Classified Instances\s+\d+\s+([\d.]+)',output).group(1))
tmp=build/'resumen.tmp'
tmp.write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
tmp.replace('resumen.json')
print(result)
