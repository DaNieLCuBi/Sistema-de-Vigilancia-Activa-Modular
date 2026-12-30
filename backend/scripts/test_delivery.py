"""Local delivery contract. No external requests."""
import os
os.environ.update(PMV_ISOLATED_TEST='1',TELEGRAM_BOT_TOKEN='',TELEGRAM_CHAT_ID='',GEMINI_API_KEY='')
from unittest.mock import patch,Mock
from tempfile import TemporaryDirectory
from pathlib import Path
from app.services import notificador as n

with TemporaryDirectory() as folder, patch.object(n,'TELEGRAM_BOT_TOKEN','test'), patch.object(n,'TELEGRAM_CHAT_ID','test'), patch.object(n.requests,'post') as post:
    path=Path(folder)/'test.jpg'
    path.write_bytes(b'test')
    report=''.join(f'{i}. '+('texto '*150) for i in range(1,5))
    msg=n.formatear_mensaje_alerta('MANUAL',1,{},'MEDIA',report,'a'*64)
    post.return_value=Mock(status_code=200)
    post.return_value.json.return_value={'ok':True}
    assert n.enviar_alerta_telegram(msg,path)
    calls=post.call_args_list
    assert 'photo' in calls[0].kwargs['files']
    sent=calls[0].kwargs['data']['caption']+''.join(c.kwargs['data']['text'] for c in calls[1:])
    assert report in sent and 'a'*64 in sent
    post.return_value.json.return_value={'ok':False}
    assert not n.enviar_alerta_telegram(msg,path)
    print('OK Telegram simulado: foto, hash completo, cuatro secciones y rechazo')
