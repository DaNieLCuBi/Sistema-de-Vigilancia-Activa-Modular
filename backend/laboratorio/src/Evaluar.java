import java.io.*;
import java.util.*;

// Exporta la partición exacta de ArbolDecision para evaluar ambos CART.
public class Evaluar {
    static String export(ArbolDecision.Nodo n) {
        int weight=n.distribucion.values().stream().mapToInt(Integer::intValue).sum();
        if(n.esHoja()) return "[\""+n.clase+"\","+weight+"]";
        String value=n.valor==null ? Double.toString(n.umbral) : "\""+n.valor+"\"";
        return "[\""+n.atributo+"\","+weight+","+value+","+export(n.si)+","+export(n.no)+"]";
    }

    public static void main(String[] args) throws IOException {
        ArbolDecision.cargar("eventos_cruce.csv");
        var rows = new ArrayList<>(ArbolDecision.filas);
        Collections.shuffle(rows, new Random(42));
        int cut = (int)(rows.size() * .7);
        var tree = ArbolDecision.construir(rows.subList(0, cut), 0);
        ArbolDecision.podar(tree);
        java.nio.file.Files.writeString(java.nio.file.Path.of("cart.json"),export(tree));
        try (var out = new PrintWriter("build/particion.csv", "UTF-8")) {
            out.println("id,placa_oculta,cart");
            for (int i=0; i<rows.size(); i++) {
                var row = rows.get(i);
                out.println(row.get("id")+","+row.get("placa_oculta")+","+
                    (i<cut ? "" : ArbolDecision.predecir(tree,row)));
            }
        }
    }
}
