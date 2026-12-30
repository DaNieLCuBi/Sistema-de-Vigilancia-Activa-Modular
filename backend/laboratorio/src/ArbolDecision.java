import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.TreeSet;

/**
 * Árbol de decisión (CART, índice de Gini) escrito desde cero, sin librerías, para clasificar el
 * nivel de riesgo de los eventos de un cruce de Lima: NORMAL / SOSPECHOSO / ALERTA (dataset simulado).
 *
 * Todo lo importante es RECURSIVO:
 *   construir()  → elige la mejor pregunta, parte los datos y se llama a sí mismo en cada mitad
 *   predecir()   → baja por el árbol respondiendo preguntas hasta llegar a una hoja
 *   imprimir()   → muestra el árbol como reglas legibles
 *   podar()      → une ramas cuyas dos hojas dicen lo mismo (simplifica sin perder exactitud)
 *   aJava()      → convierte el árbol aprendido en código Java (if / else)
 *
 * Ingeniería de atributos: además de `placa` (VISIBLE / SEMICUBIERTA / CUBIERTA / SIN_PLACA) se calcula
 * `placa_oculta` (SI / NO). Con una sola pregunta el árbol separa lo que antes le costaba tres niveles.
 *
 * Uso:  javac ArbolDecision.java && java ArbolDecision eventos_cruce.csv [profundidad_max]
 */
public class ArbolDecision {

    // Atributos que usa el modelo (se excluyen id, fecha, cámara y confianza: no describen el comportamiento).
    static final String[] ATRIBUTOS = {"hora", "iluminacion", "tipo_objeto", "ocupantes", "casco_peaton", "placa",
            "placa_oculta", "agresion", "gesto_arma", "velocidad_kmh", "permanencia_seg", "pasadas_30min"};
    static final String OBJETIVO = "nivel_riesgo";

    // ------------------------------------------------------------------ estructura del árbol
    static class Nodo {
        // Hoja
        String clase;                      // predicción (clase mayoritaria)
        Map<String, Integer> distribucion; // cuántos de cada clase llegaron aquí
        // Nodo interno: pregunta "atributo <= umbral" (numérico) o "atributo == valor" (categórico)
        String atributo;
        double umbral;
        String valor;
        Nodo si, no;

        boolean esHoja() { return si == null; }

        String pregunta() {
            return valor == null ? String.format(Locale.US, "%s <= %.1f", atributo, umbral) : atributo + " == " + valor;
        }
    }

    // ------------------------------------------------------------------ datos
    static List<Map<String, String>> filas = new ArrayList<>();
    static Map<String, Boolean> esNumerico = new HashMap<>();
    static Map<String, Double> importancia = new LinkedHashMap<>();
    static int profMax = 5, minMuestras = 10, minHoja = 5; // minHoja: evita hojas creadas por 1 dato ruidoso

    public static void main(String[] args) throws IOException {
        String ruta = args.length > 0 ? args[0] : "eventos_cruce.csv";
        if (args.length > 1) profMax = Integer.parseInt(args[1]);
        cargar(ruta);

        // División 70 % entrenamiento / 30 % prueba (semilla fija: resultados reproducibles).
        List<Map<String, String>> datos = new ArrayList<>(filas);
        Collections.shuffle(datos, new Random(42));
        int corte = (int) (datos.size() * 0.7);
        List<Map<String, String>> entrenamiento = datos.subList(0, corte), prueba = datos.subList(corte, datos.size());
        System.out.printf("Eventos: %d  (entrenamiento %d, prueba %d)%n", datos.size(), entrenamiento.size(), prueba.size());

        // 1) ¿Qué profundidad conviene? Más profundo no siempre es mejor (sobreajuste).
        System.out.println("\nProfundidad  Exactitud-entrenamiento  Exactitud-prueba  Nodos");
        for (int p : new int[]{1, 2, 3, 4, 5, 6, 8, 12}) {
            int guardar = profMax;
            profMax = p;
            Nodo a = construir(entrenamiento, 0);
            System.out.printf(Locale.US, "%6d %18.1f %% %16.1f %% %7d%n", p, 100 * exactitud(a, entrenamiento), 100 * exactitud(a, prueba), contarNodos(a));
            profMax = guardar;
        }

        // 2) Modelo final.
        for (String at : ATRIBUTOS) importancia.put(at, 0.0);
        Nodo arbol = construir(entrenamiento, 0);
        int antes = contarNodos(arbol);
        podar(arbol);
        System.out.printf("%nPoda: %d → %d nodos (misma exactitud en prueba: %.1f %%)%n", antes, contarNodos(arbol), 100 * exactitud(arbol, prueba));
        System.out.printf("Árbol final (profundidad máx. %d): %d nodos, %d hojas, profundidad real %d%n",
                profMax, contarNodos(arbol), contarHojas(arbol), profundidad(arbol));
        System.out.println("\n--- Reglas aprendidas ---");
        imprimir(arbol, "");

        // 3) Evaluación en datos que el árbol NUNCA vio.
        evaluar(arbol, prueba);

        // 4) Importancia de cada atributo (cuánto redujo la impureza en total).
        System.out.println("\n--- Importancia de atributos (reducción de Gini) ---");
        double total = importancia.values().stream().mapToDouble(Double::doubleValue).sum();
        importancia.entrySet().stream().sorted((x, y) -> Double.compare(y.getValue(), x.getValue()))
                .filter(e -> e.getValue() > 0)
                .forEach(e -> System.out.printf(Locale.US, "  %-16s %5.1f %%  %s%n", e.getKey(), 100 * e.getValue() / total,
                        "█".repeat((int) Math.round(40 * e.getValue() / total))));

        // 5) Casos nuevos que llegan de la cámara.
        System.out.println("\n--- Predicción de eventos nuevos ---");
        predecirCaso(arbol, "Moto, 2 ocupantes, placa visible, de día, 1 pasada",
                "hora=10,iluminacion=DIA,tipo_objeto=MOTO,ocupantes=2,casco_peaton=NO,placa=VISIBLE,agresion=NO,gesto_arma=NO,velocidad_kmh=34,permanencia_seg=12,pasadas_30min=1");
        predecirCaso(arbol, "Moto, 2 ocupantes, placa CUBIERTA, de noche",
                "hora=20,iluminacion=NOCHE,tipo_objeto=MOTO,ocupantes=2,casco_peaton=NO,placa=CUBIERTA,agresion=NO,gesto_arma=NO,velocidad_kmh=28,permanencia_seg=20,pasadas_30min=1");
        predecirCaso(arbol, "Moto, 2 ocupantes, placa visible, 4 pasadas en 30 min",
                "hora=19,iluminacion=NOCHE,tipo_objeto=MOTO,ocupantes=2,casco_peaton=NO,placa=VISIBLE,agresion=NO,gesto_arma=NO,velocidad_kmh=18,permanencia_seg=25,pasadas_30min=4");
        predecirCaso(arbol, "Peatón con casco parado 5 minutos en la esquina",
                "hora=18,iluminacion=NOCHE,tipo_objeto=PEATON,ocupantes=0,casco_peaton=SI,placa=NA,agresion=NO,gesto_arma=NO,velocidad_kmh=1,permanencia_seg=300,pasadas_30min=1");
        predecirCaso(arbol, "Grupo de personas con conato de pelea, de día",
                "hora=13,iluminacion=DIA,tipo_objeto=GRUPO_PERSONAS,ocupantes=0,casco_peaton=NO,placa=NA,agresion=SI,gesto_arma=NO,velocidad_kmh=2,permanencia_seg=200,pasadas_30min=1");
        predecirCaso(arbol, "Peatón con gesto de sacar un arma",
                "hora=9,iluminacion=DIA,tipo_objeto=PEATON,ocupantes=0,casco_peaton=NO,placa=NA,agresion=NO,gesto_arma=SI,velocidad_kmh=3,permanencia_seg=30,pasadas_30min=1");

        // 6) El modelo convertido en código: se puede pegar en cualquier sistema Java (sin librerías).
        System.out.println("\n--- El árbol como código Java ---");
        System.out.println("// e = atributos del evento, incluido placa_oculta (SI/NO)");
        System.out.println("static String nivelRiesgo(Map<String, String> e) {");
        aJava(arbol, "    ");
        System.out.println("}");
    }

    // ================================================================== CONSTRUCCIÓN (recursiva)
    static Nodo construir(List<Map<String, String>> datos, int prof) {
        Nodo nodo = new Nodo();
        nodo.distribucion = distribucion(datos);
        nodo.clase = mayoritaria(nodo.distribucion);

        // Casos base: profundidad máxima, pocos datos o nodo puro → HOJA.
        if (prof >= profMax || datos.size() < minMuestras || nodo.distribucion.size() == 1) return nodo;

        // Buscar la pregunta que más reduce la impureza (Gini).
        double giniPadre = gini(nodo.distribucion, datos.size());
        double mejorGanancia = 1e-9;
        for (String at : ATRIBUTOS) {
            for (Object corte : candidatos(datos, at)) {
                List<Map<String, String>> si = new ArrayList<>(), no = new ArrayList<>();
                partir(datos, at, corte, si, no);
                if (si.size() < minHoja || no.size() < minHoja) continue;
                double giniHijos = (si.size() * gini(distribucion(si), si.size()) + no.size() * gini(distribucion(no), no.size())) / datos.size();
                double ganancia = giniPadre - giniHijos;
                if (ganancia > mejorGanancia) {
                    mejorGanancia = ganancia;
                    nodo.atributo = at;
                    if (corte instanceof Double) { nodo.umbral = (Double) corte; nodo.valor = null; }
                    else nodo.valor = (String) corte;
                }
            }
        }
        if (nodo.atributo == null) return nodo; // ninguna pregunta mejora: HOJA

        List<Map<String, String>> si = new ArrayList<>(), no = new ArrayList<>();
        partir(datos, nodo.atributo, nodo.valor == null ? (Object) nodo.umbral : nodo.valor, si, no);
        importancia.merge(nodo.atributo, mejorGanancia * datos.size(), Double::sum);
        nodo.si = construir(si, prof + 1);   // ← llamada recursiva: rama "sí"
        nodo.no = construir(no, prof + 1);   // ← llamada recursiva: rama "no"
        return nodo;
    }

    /** Índice de Gini: probabilidad de equivocarse al etiquetar al azar según la distribución del nodo. 0 = puro. */
    static double gini(Map<String, Integer> dist, int n) {
        double suma = 0;
        for (int c : dist.values()) suma += Math.pow((double) c / n, 2);
        return 1 - suma;
    }

    /** Cortes posibles: puntos medios entre valores numéricos distintos, o cada categoría. */
    static List<Object> candidatos(List<Map<String, String>> datos, String at) {
        TreeSet<String> cat = new TreeSet<>();
        TreeSet<Double> num = new TreeSet<>();
        for (Map<String, String> f : datos) {
            if (esNumerico.get(at)) num.add(Double.parseDouble(f.get(at)));
            else cat.add(f.get(at));
        }
        List<Object> out = new ArrayList<>();
        if (!esNumerico.get(at)) { out.addAll(cat); return out; }
        Double[] v = num.toArray(new Double[0]);
        int paso = Math.max(1, v.length / 32); // limitar candidatos en atributos continuos (velocidad)
        for (int i = 0; i + paso < v.length; i += paso) out.add((v[i] + v[i + paso]) / 2);
        return out;
    }

    static void partir(List<Map<String, String>> datos, String at, Object corte, List<Map<String, String>> si, List<Map<String, String>> no) {
        for (Map<String, String> f : datos) (cumple(f, at, corte) ? si : no).add(f);
    }

    static boolean cumple(Map<String, String> f, String at, Object corte) {
        if (corte instanceof Double) return Double.parseDouble(f.get(at)) <= (Double) corte;
        return f.get(at).equals(corte);
    }

    // ================================================================== USO (recursivo)
    static String predecir(Nodo n, Map<String, String> fila) {
        if (n.esHoja()) return n.clase;                                       // caso base
        boolean r = cumple(fila, n.atributo, n.valor == null ? (Object) n.umbral : n.valor);
        return predecir(r ? n.si : n.no, fila);                               // caso recursivo
    }

    static void imprimir(Nodo n, String sangria) {
        if (n.esHoja()) {
            System.out.println(sangria + "→ " + n.clase + "  " + n.distribucion);
            return;
        }
        System.out.println(sangria + "¿" + n.pregunta() + "?");
        System.out.println(sangria + "├─ sí:");
        imprimir(n.si, sangria + "│   ");
        System.out.println(sangria + "└─ no:");
        imprimir(n.no, sangria + "    ");
    }

    static void aJava(Nodo n, String s) {
        if (n.esHoja()) { System.out.println(s + "return \"" + n.clase + "\";"); return; }
        String cond = n.valor == null
                ? String.format(Locale.US, "Double.parseDouble(e.get(\"%s\")) <= %.1f", n.atributo, n.umbral)
                : String.format("e.get(\"%s\").equals(\"%s\")", n.atributo, n.valor);
        System.out.println(s + "if (" + cond + ") {");
        aJava(n.si, s + "    ");
        System.out.println(s + "} else {");
        aJava(n.no, s + "    ");
        System.out.println(s + "}");
    }

    /** Post-poda recursiva: primero poda los hijos; si ambos quedan como hojas con la misma clase, los une. */
    static void podar(Nodo n) {
        if (n.esHoja()) return;
        podar(n.si);
        podar(n.no);
        if (n.si.esHoja() && n.no.esHoja() && n.si.clase.equals(n.no.clase)) {
            n.si = null;
            n.no = null;
            n.atributo = null;
        }
    }

    static int contarNodos(Nodo n) { return n.esHoja() ? 1 : 1 + contarNodos(n.si) + contarNodos(n.no); }
    static int contarHojas(Nodo n) { return n.esHoja() ? 1 : contarHojas(n.si) + contarHojas(n.no); }
    static int profundidad(Nodo n) { return n.esHoja() ? 0 : 1 + Math.max(profundidad(n.si), profundidad(n.no)); }

    // ================================================================== EVALUACIÓN
    static double exactitud(Nodo a, List<Map<String, String>> datos) {
        int ok = 0;
        for (Map<String, String> f : datos) if (predecir(a, f).equals(f.get(OBJETIVO))) ok++;
        return (double) ok / datos.size();
    }

    static void evaluar(Nodo a, List<Map<String, String>> prueba) {
        String[] clases = {"NORMAL", "SOSPECHOSO", "ALERTA"};
        int[][] m = new int[3][3];
        for (Map<String, String> f : prueba) {
            m[Arrays.asList(clases).indexOf(f.get(OBJETIVO))][Arrays.asList(clases).indexOf(predecir(a, f))]++;
        }
        System.out.println("\n--- Evaluación con datos de prueba ---");
        System.out.printf(Locale.US, "Exactitud: %.1f %%   (siempre decir NORMAL daría %.1f %%)%n", 100 * exactitud(a, prueba),
                100.0 * (m[0][0] + m[0][1] + m[0][2]) / prueba.size());
        System.out.println("Matriz de confusión (filas = real, columnas = predicho):");
        System.out.printf("%14s %10s %10s %10s%n", "", "NORMAL", "SOSPECH.", "ALERTA");
        for (int i = 0; i < 3; i++) System.out.printf("%14s %10d %10d %10d%n", clases[i], m[i][0], m[i][1], m[i][2]);
        for (int i = 0; i < 3; i++) {
            int realI = m[i][0] + m[i][1] + m[i][2], predI = m[0][i] + m[1][i] + m[2][i];
            System.out.printf(Locale.US, "  %-11s precisión %5.1f %%   sensibilidad (recall) %5.1f %%%n", clases[i],
                    predI == 0 ? 0 : 100.0 * m[i][i] / predI, realI == 0 ? 0 : 100.0 * m[i][i] / realI);
        }
        System.out.println("  En seguridad importa sobre todo la SENSIBILIDAD de ALERTA (no dejar pasar un evento grave),");
        System.out.println("  pero cada falso positivo es una persona inocente señalada: la alerta va a un operador humano.");
    }

    static String placaOculta(String placa) {
        return placa.equals("CUBIERTA") || placa.equals("SEMICUBIERTA") || placa.equals("SIN_PLACA") ? "SI" : "NO";
    }

    static void predecirCaso(Nodo a, String descripcion, String kv) {
        Map<String, String> f = new HashMap<>();
        for (String par : kv.split(",")) { String[] p = par.split("="); f.put(p[0], p[1]); }
        f.put("placa_oculta", placaOculta(f.get("placa")));
        System.out.printf("  %-58s → %s%n", descripcion, predecir(a, f));
    }

    // ================================================================== utilidades
    static Map<String, Integer> distribucion(List<Map<String, String>> datos) {
        Map<String, Integer> d = new TreeMap2();
        for (Map<String, String> f : datos) d.merge(f.get(OBJETIVO), 1, Integer::sum);
        return d;
    }

    /** TreeMap con orden fijo de clases para que la salida sea legible. */
    static class TreeMap2 extends java.util.TreeMap<String, Integer> {
        TreeMap2() { super((x, y) -> Integer.compare(orden(x), orden(y))); }
        static int orden(String c) { return c.equals("NORMAL") ? 0 : c.equals("SOSPECHOSO") ? 1 : c.equals("ALERTA") ? 2 : 3; }
    }

    static String mayoritaria(Map<String, Integer> d) {
        return Collections.max(d.entrySet(), Map.Entry.comparingByValue()).getKey();
    }

    static void cargar(String ruta) throws IOException {
        try (BufferedReader br = new BufferedReader(new FileReader(ruta))) {
            String[] cab = br.readLine().split(",");
            String linea;
            while ((linea = br.readLine()) != null) {
                String[] v = linea.split(",");
                Map<String, String> f = new HashMap<>();
                for (int i = 0; i < cab.length; i++) f.put(cab[i], v[i]);
                f.put("placa_oculta", placaOculta(f.get("placa")));   // atributo derivado
                filas.add(f);
            }
        }
        for (String at : ATRIBUTOS) {
            boolean num = true;
            for (Map<String, String> f : filas) {
                try { Double.parseDouble(f.get(at)); } catch (NumberFormatException e) { num = false; break; }
            }
            esNumerico.put(at, num);
        }
    }
}
