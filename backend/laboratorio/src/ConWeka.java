import java.io.File;
import java.util.Random;

import weka.classifiers.Evaluation;
import weka.classifiers.trees.J48;
import weka.core.DenseInstance;
import weka.core.Instance;
import weka.core.Instances;
import weka.core.converters.CSVLoader;
import weka.filters.Filter;
import weka.filters.unsupervised.attribute.Remove;

/**
 * El mismo problema con Weka (Univ. de Waikato), la librería de machine learning en Java más usada en
 * docencia. J48 es la implementación Java del algoritmo C4.5 (ganancia de información, divisiones
 * MÚLTIPLES en atributos categóricos y poda por confianza).
 *
 * Uso:  javac -cp weka.jar ConWeka.java && java -cp weka.jar:bounce.jar:. ConWeka eventos_cruce.csv
 * (bounce.jar es una dependencia de Weka; el aviso "mtj jar files are not available" es inofensivo).
 */
public class ConWeka {
    static Instances cargar(String ruta) throws Exception {
        // 1) Cargar el CSV: Weka detecta qué columnas son numéricas y cuáles categóricas (nominales).
        CSVLoader loader = new CSVLoader();
        loader.setSource(new File(ruta));
        Instances datos = loader.getDataSet();

        // 2) Quitar columnas que no describen el comportamiento: id, fecha_hora, camara, dia_semana, confianza.
        Remove quitar = new Remove();
        quitar.setAttributeIndices("1,2,3,5,16");
        quitar.setInputFormat(datos);
        datos = Filter.useFilter(datos, quitar);
        datos.setClassIndex(datos.numAttributes() - 1); // última columna = nivel_riesgo
        return datos;
    }

    static J48 entrenar(Instances datos) throws Exception {

        // 3) Entrenar el árbol J48 (C4.5). -C confianza de poda, -M mínimo de eventos por hoja.
        J48 arbol = new J48();
        arbol.setOptions(new String[]{"-C", "0.25", "-M", "5"});
        arbol.buildClassifier(datos);
        return arbol;
    }

    public static void main(String[] args) throws Exception {
        Instances datos = cargar(args.length > 0 ? args[0] : "eventos_cruce.csv");
        System.out.println("Atributos usados: " + datos.numAttributes() + " · eventos: " + datos.numInstances());
        J48 arbol = entrenar(datos);
        System.out.println(arbol); // el árbol aprendido en texto

        // 4) Validación cruzada de 10 pliegues: entrena 10 veces con 90 % y prueba con el 10 % restante.
        Evaluation eval = new Evaluation(datos);
        eval.crossValidateModel(arbol, datos, 10, new Random(42));
        System.out.println(eval.toSummaryString("=== Validación cruzada (10 pliegues) ===", false));
        System.out.println(eval.toClassDetailsString("=== Detalle por clase ==="));
        System.out.println(eval.toMatrixString("=== Matriz de confusión ==="));

        // 5) Clasificar un evento nuevo: moto con 2 ocupantes y placa cubierta, de noche.
        Instance nuevo = new DenseInstance(datos.numAttributes());
        nuevo.setDataset(datos);
        nuevo.setValue(datos.attribute("hora"), 20);
        nuevo.setValue(datos.attribute("iluminacion"), "NOCHE");
        nuevo.setValue(datos.attribute("tipo_objeto"), "MOTO");
        nuevo.setValue(datos.attribute("ocupantes"), 2);
        nuevo.setValue(datos.attribute("casco_peaton"), "NO");
        nuevo.setValue(datos.attribute("placa"), "CUBIERTA");
        nuevo.setValue(datos.attribute("agresion"), "NO");
        nuevo.setValue(datos.attribute("gesto_arma"), "NO");
        nuevo.setValue(datos.attribute("velocidad_kmh"), 28);
        nuevo.setValue(datos.attribute("permanencia_seg"), 20);
        nuevo.setValue(datos.attribute("pasadas_30min"), 1);
        double[] probs = arbol.distributionForInstance(nuevo);
        System.out.println("Evento nuevo: moto, 2 ocupantes, placa CUBIERTA, de noche");
        for (int i = 0; i < probs.length; i++)
            System.out.printf("  P(%s) = %.2f%n", datos.classAttribute().value(i), probs[i]);
    }
}
