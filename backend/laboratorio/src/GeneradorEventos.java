import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.TextStyle;
import java.util.Locale;
import java.util.Random;

/**
 * Genera un dataset SIMULADO de eventos que registraría una app de monitoreo de cámaras
 * ciudadanas en un cruce importante de Lima (datos ficticios, solo para fines educativos).
 *
 * Cada fila es un "evento positivo" que el detector de visión (p. ej. YOLO) reportó en un cuadro de video:
 * una moto, un peatón, un grupo de personas o un auto, con las señales observadas en ese momento.
 *
 * La columna objetivo `nivel_riesgo` (NORMAL / SOSPECHOSO / ALERTA) la asigna aquí una regla OCULTA con ruido;
 * el árbol de decisión deberá DESCUBRIR esa regla a partir de los datos.
 *
 * Uso:  javac GeneradorEventos.java && java GeneradorEventos 3000 eventos_cruce.csv
 */
public class GeneradorEventos {

    static final String[] TIPOS = {"MOTO", "PEATON", "AUTO", "GRUPO_PERSONAS"};
    static final double[] PROB_TIPO = {0.40, 0.30, 0.20, 0.10};
    static final String[] CAMARAS = {"CAM-01-NORTE", "CAM-02-SUR", "CAM-03-ESTE", "CAM-04-OESTE"};

    public static void main(String[] args) throws IOException {
        int n = args.length > 0 ? Integer.parseInt(args[0]) : 3000;
        String salida = args.length > 1 ? args[1] : "eventos_cruce.csv";
        Random rnd = new Random(2026); // semilla fija: todos los alumnos obtienen el mismo dataset

        LocalDateTime inicio = LocalDateTime.of(2026, 11, 2, 0, 0);
        DateTimeFormatter fmt = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");
        int[] conteo = new int[3];

        try (PrintWriter out = new PrintWriter(new FileWriter(salida))) {
            out.println("id,fecha_hora,camara,hora,dia_semana,iluminacion,tipo_objeto,ocupantes,casco_peaton,"
                    + "placa,agresion,gesto_arma,velocidad_kmh,permanencia_seg,pasadas_30min,confianza,nivel_riesgo");
            for (int id = 1; id <= n; id++) {
                // Momento del evento: 4 semanas, con más tráfico en horas punta.
                int dia = rnd.nextInt(28);
                int hora = horaConPicos(rnd);
                LocalDateTime t = inicio.plusDays(dia).plusHours(hora).plusMinutes(rnd.nextInt(60)).plusSeconds(rnd.nextInt(60));
                String iluminacion = (hora >= 6 && hora < 18) ? "DIA" : "NOCHE";
                String tipo = elegir(TIPOS, PROB_TIPO, rnd);

                int ocupantes = 0;
                boolean cascoPeaton = false, agresion = false, gestoArma = false;
                String placa = "NA";
                double velocidad = 0;
                int permanencia = 5 + rnd.nextInt(40);
                int pasadas = 1;

                switch (tipo) {
                    case "MOTO":
                        ocupantes = rnd.nextDouble() < 0.62 ? 1 : (rnd.nextDouble() < 0.93 ? 2 : 3);
                        double p = rnd.nextDouble();
                        placa = p < 0.82 ? "VISIBLE" : p < 0.90 ? "SEMICUBIERTA" : p < 0.95 ? "CUBIERTA" : "SIN_PLACA";
                        velocidad = 15 + rnd.nextGaussian() * 8 + 20;
                        pasadas = rnd.nextDouble() < 0.88 ? 1 : 2 + rnd.nextInt(4); // merodeo: vuelve a pasar
                        gestoArma = rnd.nextDouble() < 0.025;
                        break;
                    case "PEATON":
                        cascoPeaton = rnd.nextDouble() < 0.12; // persona caminando con casco puesto
                        permanencia = cascoPeaton && rnd.nextDouble() < 0.5 ? 90 + rnd.nextInt(400) : 10 + rnd.nextInt(150);
                        velocidad = 3 + rnd.nextGaussian();
                        agresion = rnd.nextDouble() < 0.03;
                        gestoArma = rnd.nextDouble() < 0.015;
                        break;
                    case "GRUPO_PERSONAS":
                        permanencia = 30 + rnd.nextInt(600);
                        velocidad = 2 + Math.abs(rnd.nextGaussian());
                        agresion = rnd.nextDouble() < 0.18; // conato de pelea
                        gestoArma = rnd.nextDouble() < 0.03;
                        break;
                    default: // AUTO
                        double q = rnd.nextDouble();
                        placa = q < 0.93 ? "VISIBLE" : q < 0.97 ? "SEMICUBIERTA" : "CUBIERTA";
                        velocidad = 25 + rnd.nextGaussian() * 10;
                        pasadas = rnd.nextDouble() < 0.95 ? 1 : 2 + rnd.nextInt(3);
                }
                velocidad = Math.max(0, velocidad);
                double confianza = 0.55 + rnd.nextDouble() * 0.44; // confianza del detector de visión

                String riesgo = reglaOculta(tipo, ocupantes, cascoPeaton, placa, agresion, gestoArma,
                        iluminacion, permanencia, pasadas);
                // Ruido: el etiquetado humano también se equivoca (~4 %).
                if (rnd.nextDouble() < 0.04) riesgo = new String[]{"NORMAL", "SOSPECHOSO", "ALERTA"}[rnd.nextInt(3)];
                conteo[riesgo.equals("NORMAL") ? 0 : riesgo.equals("SOSPECHOSO") ? 1 : 2]++;

                out.printf(Locale.US, "%d,%s,%s,%d,%s,%s,%s,%d,%s,%s,%s,%s,%.1f,%d,%d,%.2f,%s%n",
                        id, t.format(fmt), CAMARAS[rnd.nextInt(CAMARAS.length)], hora,
                        t.getDayOfWeek().getDisplayName(TextStyle.FULL, new Locale("es", "PE")).toUpperCase(new Locale("es", "PE")), iluminacion, tipo, ocupantes, si(cascoPeaton), placa,
                        si(agresion), si(gestoArma), velocidad, permanencia, pasadas, confianza, riesgo);
            }
        }
        System.out.printf("Dataset '%s' generado: %d eventos → NORMAL=%d, SOSPECHOSO=%d, ALERTA=%d%n",
                salida, n, conteo[0], conteo[1], conteo[2]);
    }

    /**
     * La "verdad" que el modelo debe aprender. Nótese que DOS OCUPANTES por sí solo NO es sospechoso:
     * solo lo es combinado con placa oculta o con merodeo. Así se discute en clase el riesgo de perfilar.
     */
    static String reglaOculta(String tipo, int ocupantes, boolean casco, String placa, boolean agresion,
                              boolean gestoArma, String luz, int permanencia, int pasadas) {
        boolean placaOculta = placa.equals("CUBIERTA") || placa.equals("SIN_PLACA") || placa.equals("SEMICUBIERTA");
        if (gestoArma) return "ALERTA";
        if (agresion) return luz.equals("NOCHE") || tipo.equals("GRUPO_PERSONAS") ? "ALERTA" : "SOSPECHOSO";
        if (tipo.equals("MOTO")) {
            if (ocupantes >= 2 && placaOculta) return "ALERTA";
            if (placaOculta) return "SOSPECHOSO";
            if (ocupantes >= 2 && pasadas >= 3) return "SOSPECHOSO";
            return "NORMAL";
        }
        if (casco && permanencia > 120) return "SOSPECHOSO"; // peatón con casco que se queda merodeando
        if (tipo.equals("AUTO") && placaOculta && pasadas >= 2) return "SOSPECHOSO";
        return "NORMAL";
    }

    static int horaConPicos(Random rnd) {
        // Mezcla: 35 % hora punta mañana (7-9), 35 % hora punta tarde-noche (17-21), 30 % resto del día.
        double r = rnd.nextDouble();
        if (r < 0.35) return 7 + rnd.nextInt(3);
        if (r < 0.70) return 17 + rnd.nextInt(5);
        return rnd.nextInt(24);
    }

    static String elegir(String[] opciones, double[] probs, Random rnd) {
        double r = rnd.nextDouble(), acum = 0;
        for (int i = 0; i < opciones.length; i++) {
            acum += probs[i];
            if (r < acum) return opciones[i];
        }
        return opciones[opciones.length - 1];
    }

    static String si(boolean b) { return b ? "SI" : "NO"; }
}
