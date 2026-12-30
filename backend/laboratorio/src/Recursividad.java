import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * Recursividad aplicada al caso: eventos de cámaras ciudadanas en un cruce de Lima (dataset simulado).
 *
 *   1. Recursión lineal ........ contar alertas (con traza de la pila de llamadas)
 *   2. Divide y vencerás ....... encontrar la hora pico de alertas
 *   3. Búsqueda binaria ........ ¿cuántos eventos hubo en una franja horaria? (sobre fechas ordenadas)
 *   4. Backtracking + poda ..... ¿qué COMBINACIONES de señales anticipan una ALERTA?
 *
 * Uso:  javac Recursividad.java && java Recursividad eventos_cruce.csv
 */
public class Recursividad {

    /** Un evento con solo lo que necesitamos aquí. */
    static class Evento {
        String fechaHora, tipo, placa, iluminacion, nivel;
        int hora, ocupantes, permanencia, pasadas;
        boolean casco, agresion, gestoArma;
    }

    public static void main(String[] args) throws IOException {
        List<Evento> eventos = leer(args.length > 0 ? args[0] : "eventos_cruce.csv");
        System.out.println("Eventos leídos: " + eventos.size());

        // ---------------------------------------------------------------- 1. Recursión lineal
        titulo("1. Recursión lineal: contar eventos en ALERTA");
        int a0 = 0;
        while (!eventos.get(a0 + 2).nivel.equals("ALERTA")) a0++; // un tramo de 4 eventos que incluya una ALERTA
        System.out.println("Traza de la pila con 4 eventos (cada nivel = una llamada que espera a la siguiente):");
        contarConTraza(eventos.subList(a0, a0 + 4), 0, "ALERTA", 0);
        int alertas = contar(eventos, 0, "ALERTA");
        System.out.println("Total de eventos en ALERTA: " + alertas);
        // Ojo: la profundidad de la pila crece con n. Con millones de eventos -> StackOverflowError.
        // En producción se usa un bucle o recursión de cola convertida a iteración.

        // ---------------------------------------------------------------- 2. Divide y vencerás
        titulo("2. Divide y vencerás: hora pico de ALERTAS");
        int[] porHora = new int[24];
        for (Evento e : eventos) if (!e.nivel.equals("NORMAL")) porHora[e.hora]++;
        int pico = horaPico(porHora, 0, 23);
        System.out.printf("Hora con más eventos SOSPECHOSO/ALERTA: %02d:00 – %02d:59 (%d eventos)%n", pico, pico, porHora[pico]);
        System.out.println("Histograma (cada █ = 5 eventos):");
        for (int h = 0; h < 24; h++) System.out.printf("  %02dh %s %d%n", h, "█".repeat(porHora[h] / 5), porHora[h]);

        // ---------------------------------------------------------------- 3. Búsqueda binaria
        titulo("3. Búsqueda binaria recursiva: eventos en una franja");
        List<String> fechas = new ArrayList<>();
        for (Evento e : eventos) fechas.add(e.fechaHora); // formato yyyy-MM-dd HH:mm:ss -> ordena como texto
        Collections.sort(fechas);
        String desde = "2026-11-14 18:00:00", hasta = "2026-11-14 21:00:00";
        int i0 = primeraPosicion(fechas, desde, 0, fechas.size());
        int i1 = primeraPosicion(fechas, hasta, 0, fechas.size());
        System.out.printf("Eventos entre %s y %s: %d  (búsqueda en ~%d pasos en vez de %d)%n",
                desde, hasta, i1 - i0, (int) Math.ceil(Math.log(fechas.size()) / Math.log(2)), fechas.size());

        // ---------------------------------------------------------------- 4. Backtracking
        titulo("4. Backtracking: combinaciones de señales que anticipan ALERTA");
        String[] senales = {"DOS_O_MAS_OCUPANTES", "PLACA_OCULTA", "MERODEO(>=3 pasadas)", "CASCO_PEATON",
                "AGRESION", "GESTO_ARMA", "NOCHE"};
        List<String> resultados = new ArrayList<>();
        explorar(eventos, senales, 0, new ArrayList<>(), 15, resultados);
        resultados.sort(Collections.reverseOrder());
        System.out.println("P(ALERTA | combinación)  soporte  combinación   (mín. 15 eventos, poda si no se cumple)");
        for (int k = 0; k < Math.min(10, resultados.size()); k++) System.out.println("  " + resultados.get(k).substring(6));
        System.out.printf("Tasa base de ALERTA en todo el dataset: %.1f %%%n", 100.0 * alertas / eventos.size());
    }

    // ===== 1. Recursión lineal ==================================================================
    /** Caso base: no quedan eventos. Caso recursivo: este evento (0 o 1) + los que faltan. */
    static int contar(List<Evento> ev, int i, String nivel) {
        if (i == ev.size()) return 0;
        return (ev.get(i).nivel.equals(nivel) ? 1 : 0) + contar(ev, i + 1, nivel);
    }

    static int contarConTraza(List<Evento> ev, int i, String nivel, int prof) {
        String sangria = "  ".repeat(prof + 1);
        if (i == ev.size()) {
            System.out.println(sangria + "contar(i=" + i + ") -> caso base, devuelve 0");
            return 0;
        }
        System.out.println(sangria + "contar(i=" + i + ") evento " + ev.get(i).tipo + "/" + ev.get(i).nivel + " -> espera a contar(i=" + (i + 1) + ")");
        int resto = contarConTraza(ev, i + 1, nivel, prof + 1);
        int total = (ev.get(i).nivel.equals(nivel) ? 1 : 0) + resto;
        System.out.println(sangria + "contar(i=" + i + ") devuelve " + total);
        return total;
    }

    // ===== 2. Divide y vencerás =================================================================
    /** Devuelve la hora (índice) con el máximo: divide el día en dos mitades, resuelve cada una y compara. */
    static int horaPico(int[] v, int ini, int fin) {
        if (ini == fin) return ini;                    // caso base: una sola hora
        int mitad = (ini + fin) / 2;
        int izq = horaPico(v, ini, mitad);             // mañana / madrugada
        int der = horaPico(v, mitad + 1, fin);         // tarde / noche
        return v[izq] >= v[der] ? izq : der;           // combinar
    }

    // ===== 3. Búsqueda binaria ==================================================================
    /** Primera posición en [lo, hi) cuyo valor es >= objetivo (lower bound), sobre una lista ordenada. */
    static int primeraPosicion(List<String> ordenadas, String objetivo, int lo, int hi) {
        if (lo >= hi) return lo;                       // caso base: intervalo vacío
        int mid = (lo + hi) / 2;
        if (ordenadas.get(mid).compareTo(objetivo) < 0) return primeraPosicion(ordenadas, objetivo, mid + 1, hi);
        return primeraPosicion(ordenadas, objetivo, lo, mid);
    }

    // ===== 4. Backtracking con poda =============================================================
    /**
     * Recorre el árbol de decisiones "incluir / no incluir" cada señal (2^7 = 128 combinaciones).
     * Poda: si una combinación ya tiene menos de `minSoporte` eventos, agregarle más señales solo puede
     * reducirla más (propiedad anti-monótona, la idea del algoritmo Apriori), así que no se sigue bajando.
     */
    static void explorar(List<Evento> ev, String[] senales, int idx, List<Integer> actual, int minSoporte, List<String> out) {
        int soporte = 0, enAlerta = 0;
        for (Evento e : ev) {
            if (cumpleTodas(e, actual)) {
                soporte++;
                if (e.nivel.equals("ALERTA")) enAlerta++;
            }
        }
        if (soporte < minSoporte) return;                         // PODA
        if (!actual.isEmpty()) {
            double p = (double) enAlerta / soporte;
            StringBuilder nombre = new StringBuilder();
            for (int s : actual) nombre.append(nombre.length() > 0 ? " + " : "").append(senales[s]);
            // Prefijo numérico para ordenar por probabilidad; se recorta al imprimir.
            out.add(String.format(Locale.US, "%06d%6.1f %%  %7d   %s", (int) (p * 100000), p * 100, soporte, nombre));
        }
        for (int s = idx; s < senales.length; s++) {
            actual.add(s);                                       // elegir
            explorar(ev, senales, s + 1, actual, minSoporte, out); // explorar
            actual.remove(actual.size() - 1);                    // deshacer (backtrack)
        }
    }

    static boolean cumpleTodas(Evento e, List<Integer> senales) {
        for (int s : senales) {
            boolean ok;
            switch (s) {
                case 0: ok = e.tipo.equals("MOTO") && e.ocupantes >= 2; break;
                case 1: ok = !e.placa.equals("VISIBLE") && !e.placa.equals("NA"); break;
                case 2: ok = e.pasadas >= 3; break;
                case 3: ok = e.casco; break;
                case 4: ok = e.agresion; break;
                case 5: ok = e.gestoArma; break;
                default: ok = e.iluminacion.equals("NOCHE");
            }
            if (!ok) return false;
        }
        return true;
    }

    // ===== utilidades ===========================================================================
    static List<Evento> leer(String ruta) throws IOException {
        List<Evento> lista = new ArrayList<>();
        try (BufferedReader br = new BufferedReader(new FileReader(ruta))) {
            String[] cab = br.readLine().split(",");
            List<String> c = List.of(cab);
            String linea;
            while ((linea = br.readLine()) != null) {
                String[] v = linea.split(",");
                Evento e = new Evento();
                e.fechaHora = v[c.indexOf("fecha_hora")];
                e.hora = Integer.parseInt(v[c.indexOf("hora")]);
                e.iluminacion = v[c.indexOf("iluminacion")];
                e.tipo = v[c.indexOf("tipo_objeto")];
                e.ocupantes = Integer.parseInt(v[c.indexOf("ocupantes")]);
                e.casco = v[c.indexOf("casco_peaton")].equals("SI");
                e.placa = v[c.indexOf("placa")];
                e.agresion = v[c.indexOf("agresion")].equals("SI");
                e.gestoArma = v[c.indexOf("gesto_arma")].equals("SI");
                e.permanencia = Integer.parseInt(v[c.indexOf("permanencia_seg")]);
                e.pasadas = Integer.parseInt(v[c.indexOf("pasadas_30min")]);
                e.nivel = v[c.indexOf("nivel_riesgo")];
                lista.add(e);
            }
        }
        return lista;
    }

    static void titulo(String t) {
        System.out.println("\n" + "=".repeat(78) + "\n" + t + "\n" + "=".repeat(78));
    }
}
