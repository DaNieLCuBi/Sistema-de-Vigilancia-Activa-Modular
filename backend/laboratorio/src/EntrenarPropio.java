import java.util.*;
import java.nio.file.*;
import weka.core.*;
import weka.classifiers.trees.J48;

/** Input: ordered, de-duplicated, human-labelled records. No simulated rows. */
public class EntrenarPropio {
    static final Set<String> numeric = Set.of("hora","ocupantes","permanencia_seg","pasadas_30min","velocidad_kmh");
    static final String label = "nivel_riesgo";
    static final List<String> levels = List.of("NORMAL","SOSPECHOSO","ALERTA");

    static Instance instance(Instances schema, Map<String,String> row) {
        Instance x = new DenseInstance(schema.numAttributes());
        x.setDataset(schema);
        for (int i=0;i<schema.numAttributes();i++) {
            Attribute a=schema.attribute(i);
            String v=row.get(a.name());
            if(v==null) continue;
            if(a.isNumeric()) x.setValue(a,Double.parseDouble(v));
            else if(a.indexOfValue(v)>=0) x.setValue(a,v);
        }
        return x;
    }

    public static void main(String[] args) throws Exception {
        var lines=Files.readAllLines(Path.of("datos.tsv"));
        var header=lines.remove(0).split("\t");
        var rows=new ArrayList<Map<String,String>>();
        for(String line:lines) {
            String[] values=line.split("\t",-1);
            Map<String,String> row=new HashMap<>();
            for(int i=0;i<header.length;i++) if(!values[i].isEmpty()) row.put(header[i],values[i]);
            if(row.containsKey("placa")) row.put("placa_oculta",ArbolDecision.placaOculta(row.get("placa")));
            rows.add(row);
        }
        int split=Integer.parseInt(args[0]);
        var train=rows.subList(0,split);
        var attributes=new ArrayList<Attribute>();
        Map<String,String> fill=new TreeMap<>();
        for(String key:ArbolDecision.ATRIBUTOS) {
            boolean num=numeric.contains(key);
            ArbolDecision.esNumerico.put(key,num);
            var observed=new ArrayList<String>();
            for(var row:train) if(row.containsKey(key)) observed.add(row.get(key));
            if(num) {
                observed.sort(Comparator.comparingDouble(Double::parseDouble));
                fill.put(key,observed.isEmpty()?"0":observed.get(observed.size()/2));
                attributes.add(new Attribute(key));
            } else {
                fill.put(key,"DESCONOCIDO");
                observed.add("DESCONOCIDO");
                attributes.add(new Attribute(key,new ArrayList<>(new TreeSet<>(observed))));
            }
        }
        attributes.add(new Attribute(label,new ArrayList<>(levels)));
        Instances data=new Instances("VIGIA",attributes,split);
        data.setClassIndex(attributes.size()-1);
        for(var row:rows) {
            if(row.containsKey("placa_oculta") && !row.containsKey("placa")) row.remove("placa_oculta");
            fill.forEach(row::putIfAbsent);
        }
        for(var row:train) data.add(instance(data,row));
        var cart=ArbolDecision.construir(train,0);
        ArbolDecision.podar(cart);
        J48 j48=ConWeka.entrenar(data);
        Files.writeString(Path.of("cart.json"),Evaluar.export(cart));
        SerializationHelper.writeAll("j48.model",new Object[]{j48,new Instances(data,0)});
        int[][][] matrix=new int[2][3][3];
        for(var row:rows.subList(split,rows.size())) {
            int actual=levels.indexOf(row.get(label));
            var x=instance(data,row);
            x.setClassMissing();
            matrix[0][actual][levels.indexOf(ArbolDecision.predecir(cart,row))]++;
            matrix[1][actual][(int)j48.classifyInstance(x)]++;
        }
        Files.writeString(Path.of("matrices.json"),Arrays.deepToString(matrix));
        var props=new Properties();
        props.putAll(fill);
        try(var stream=Files.newOutputStream(Path.of("imputacion.properties"))) {
            props.store(stream,"Training defaults only");
        }
    }
}