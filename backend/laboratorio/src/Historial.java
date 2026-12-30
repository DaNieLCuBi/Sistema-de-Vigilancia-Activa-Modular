import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import weka.core.*;

// Recibe solo variables de la escena. Nunca recibe etiquetas operativas o datos personales.
public class Historial {
    static final String[] labels = {"NORMAL", "SOSPECHOSO", "ALERTA"};

    // Sin un atributo, recorrer ambas ramas según el soporte del entrenamiento.
    static void votes(ArbolDecision.Nodo n, Map<String,String> x, double weight, double[] scores) {
        if (n.esHoja()) {
            double total = size(n);
            for (int i=0; i<labels.length; i++)
                scores[i] += weight * n.distribucion.getOrDefault(labels[i],0) / total;
        } else if (!x.containsKey(n.atributo)) {
            double fraction = size(n.si) / size(n);
            votes(n.si,x,weight*fraction,scores);
            votes(n.no,x,weight*(1-fraction),scores);
        } else {
            Object cut = n.valor == null ? (Object)n.umbral : n.valor;
            votes(ArbolDecision.cumple(x,n.atributo,cut) ? n.si : n.no,x,weight,scores);
        }
    }

    static double size(ArbolDecision.Nodo node) {
        return node.distribucion.values().stream().mapToInt(Integer::intValue).sum();
    }

    public static void main(String[] args) throws Exception {
        ArbolDecision.cargar(args[0]);
        var rows = new ArrayList<>(ArbolDecision.filas);
        Collections.shuffle(rows,new Random(42));
        var cart = ArbolDecision.construir(rows.subList(0,(int)(rows.size()*.7)),0);
        ArbolDecision.podar(cart);
        Instances data = ConWeka.cargar(args[0]);
        var j48 = ConWeka.entrenar(data);
        var in = new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8));
        String[] columns = in.readLine().split("\t");
        String line;
        while ((line=in.readLine())!=null) {
            String[] fields=line.split("\t",-1);
            Map<String,String> x=new HashMap<>();
            Instance event = new DenseInstance(data.numAttributes());
            event.setDataset(data);
            for(int i=1;i<fields.length;i++) {
                if(fields[i].isEmpty()) continue;
                String key=columns[i], value=fields[i];
                x.put(key,value);
                Attribute attr=data.attribute(key);
                if(attr==null) continue;
                if(attr.isNumeric()) event.setValue(attr,Double.parseDouble(value));
                else if(attr.indexOfValue(value)>=0) event.setValue(attr,value);
            }
            double[] scores=new double[3];
            votes(cart,x,1.0,scores);
            String a=labels[Utils.maxIndex(scores)];
            String b=data.classAttribute().value((int)j48.classifyInstance(event));
            // Hora y franja por sí solas no permiten valorar una escena.
            if(!x.containsKey("tipo_objeto") && !x.containsKey("agresion") && !x.containsKey("gesto_arma"))
                a=b="SIN_DATOS";
            System.out.println("RESULT\t"+fields[0]+"\t"+a+"\t"+b);
        }
    }
}