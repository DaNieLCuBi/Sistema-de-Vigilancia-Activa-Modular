"""Diagnóstico local sin base de datos, despacho ni escritura de evidencias."""
import argparse
import json
import os
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['YOLO_OFFLINE'] = 'true'
from app.services.detector import DetectorVial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archivo', type=Path)
    parser.add_argument('--frames', type=int, default=100)
    parser.add_argument('--nivel', type=int, choices=(1, 2, 3), default=3)
    parser.add_argument('--negativo', action='store_true', help='Falla si detecta un arma')
    parser.add_argument('--recorte', type=int, nargs=4, metavar=('X1','Y1','X2','Y2'))
    parser.add_argument('--experimental',choices=['armas','casco','placas'])
    parser.add_argument('--etiquetas',type=Path)
    parser.add_argument('--umbral',type=float,default=.65)
    parser.add_argument('--device',choices=['cpu','cuda:0'],default='cpu')
    args = parser.parse_args()
    if not 0 < args.umbral <= 1:
        parser.error('Umbral fuera de rango')
    if not args.archivo.is_file() or args.frames < 1:
        parser.error('Se requiere archivo local y frames > 0')
    if args.experimental:
        from lab_metrics import run
        return run(args)
    motor = DetectorVial(device='cpu', pose=False)
    motor.configurar_nivel_confianza(args.nivel)
    print(motor.obtener_configuracion_confianza())
    cap = cv2.VideoCapture(str(args.archivo))
    total = hits = 0
    try:
        while total < args.frames:
            ok, frame = cap.read()
            if not ok:
                break
            total += 1
            _, events = motor.analizar_fotograma(frame)
            hits += bool(motor.traza_armas)
            result = dict(frame=total, modelo_inferencia=motor.modelo_inferencia, personas=motor.traza_personas, cascos=motor.traza_casco,
                          armas=motor.traza_armas, eventos=[e.get('tipo_evento') for e in events])
            if args.recorte and motor.model_casco is not None:
                a,b,c,d = args.recorte
                if not (0 <= a < c <= frame.shape[1] and 0 <= b < d <= frame.shape[0]):
                    parser.error('Recorte fuera de la imagen')
                boxes = motor.model_casco.predict(frame[b:d,a:c], device='cpu', conf=.05, verbose=False)[0].boxes
                result['solo_diagnostico_recorte'] = [
                    [motor.clases_casco.get(int(r[-1])), r[-2]] for r in boxes.data.cpu().tolist()]
            print(json.dumps(result, default=float))
    finally:
        cap.release()
    if not total:
        parser.error('No se pudo decodificar el archivo')
    print(f'Frames con candidato de arma {hits}/{total}')
    if motor.model_armas is None or 'arma_fuego' not in motor.clases_armas.values():
        print('Cobertura incompleta. Sin checkpoint especializado de armas.')
        return 2
    if args.negativo and hits:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
