# Nota: lease de verificación con escalación — 2026-12-10

Rama: `feat/verification-lease-escalation-2026-12-10` (desde `main` en
`1c48fca`). Sin desplegar a producción: espera palabra expresa de Lucas
Mateo Tabares Franco. Autorización de trabajo sobre el clon: Lucas,
2026-12-10 16:07 Bogotá, «Autorizo procesar el clon del companion».

## El hueco que cierra

La verificación era una sala de espera silenciosa: la misión pasaba a
`in-verification`, se anunciaba al verificador, pero nadie vencía ni
escalaba si el verificador no actuaba. El 2026-12-10 había 12 misiones
esperando a `w-claude1` sin lease de verificación. El watchdog existente
solo cubría el lease de reclamo de producción.

## Qué se implementó

- **Asignación al entrar a verificación.** Al pasar a `in-verification`
  (por `workflow_mission_submit_verification`, transición directa o
  `workflow_delegate_report`) la misión recibe `verifier_assignee`:
  `verifier_assignee_ref` del llamado, o el de `parameters`, o el
  verificador por defecto configurable
  (`GEMBRIDGE_COMPANION_DEFAULT_VERIFIER`, defecto `w-claude1`). Nunca el
  productor: si el candidato es el productor, cae al defecto, y si el
  defecto también es el productor, queda sin asignar y declarado en el
  historial.
- **Reclamo con lease y heartbeat** (`workflow_verification_claim`):
  el verificador reclama la verificación con vencimiento configurable
  (`ttl_seconds` o `GEMBRIDGE_COMPANION_VERIFICATION_TTL_SECONDS`, defecto
  3600 s, rango 60–86400). Re-llamar renueva (heartbeat, conserva
  `claimed_at`). Un lease vivo de otro verificador no se puede robar. El
  productor jamás puede reclamar la verificación de su propia misión.
  Reclamar limpia cualquier escalación vigente.
- **Barrido determinista** (`workflow_verification_sweep`), pensado para
  la misma cadencia del watchdog de leases (cada 5 min, cero tokens):
  un ciclo de verificación vence cuando el lease reclamado expira o
  cuando nadie reclamó dentro de la gracia (`grace_seconds`, defecto el
  TTL) desde el último anuncio. Cada vencimiento reanuncia
  (`verification_reannounces` + evento en historial). Al llegar a
  `max_reannounces` vencimientos (defecto 3, configurable por llamado o
  `GEMBRIDGE_COMPANION_VERIFICATION_MAX_REANNOUNCES`) escala con código
  visible **`B-VERIFICATION-LEASE`**: registro `verification_escalation`
  con código, desde cuándo, reanuncios y quién desbloquea. El estado
  sigue `in-verification` a propósito: un reclamo del verificador lo
  recupera de inmediato, sin pasar por `blocked` ni perder la evidencia.
  `dry_run` reporta sin escribir.
- **Escritura segura.** Todo corre dentro de la transacción existente
  (mismo lock `.queue.json.lock` que usa el companion y el watchdog).
  Antes de que el barrido escriba cambios, deja respaldo fechado
  `queue.json.bak-antes-verification-sweep-<UTC>` junto a la cola.
- **Visibilidad.** `workflow_batch_health` expone por misión
  `verifier_assignee`, dueño y vencimiento del lease de verificación,
  reanuncios y código de escalación, más listas
  `verification_escalated` y `verification_unclaimed`. Las dos
  herramientas nuevas entran al perfil de fase `verification`
  (10 → 12) y el total del companion pasa de 41 a **43 herramientas**.
- **Compatibilidad.** Campos nuevos opcionales en `MissionItem`
  (`verifier_assignee`, `verification_lease`,
  `verification_reannounces`, `verification_assigned_at`,
  `verification_last_announced_at`, `verification_escalation`); una cola
  vieja sin esos campos carga igual y el barrido reanuncia su
  verificación sin reclamar. Sin cambio de `SCHEMA_VERSION`.

## Pruebas

- Base antes del cambio: 85 pruebas en verde.
- Nuevas: `tests/test_verification_lease.py`, 11 pruebas: verificador por
  defecto nunca productor; asignado explícito y caída al defecto si se
  pide el productor; productor no puede reclamar su verificación;
  reclamo, heartbeat y lease vivo no robable; lease vencido se
  reanuncia con respaldo creado; sin reclamar reanuncia tras la gracia
  y no antes; **escalación al tercer vencimiento** y recuperación al
  reclamar; `dry_run` no escribe; cola vieja sin campos nuevos carga y
  se reanuncia; **escrituras concurrentes** (dos verificadores
  reclamando y dos barridos en paralelo, instancias separadas sobre el
  mismo `queue.json`) no corrompen la cola; herramientas registradas.
- Seis aserciones de conteo de herramientas actualizadas 41 → 43
  (dos herramientas nuevas, no regresión) y conteos del README.
- Suite completa: **96 pruebas en verde**
  (`PYTHONPATH=src python3 -m unittest discover -s tests`).

## Despliegue (solo con palabra de Lucas)

1. Respaldo previo en el servidor: copia fechada de `queue.json` y del
   código companion desplegado, con md5 anotado.
2. Fusionar la rama a la rama que corre producción o desplegar la rama
   en carpeta paralela y apuntar el hub a ella, según la práctica de la
   casa; reiniciar el companion solo en ventana aprobada.
3. Invalidar la caché de herramientas del hub tras el despliegue y
   verificar el conteo servido: companion 43, total esperado 67
   (24 nativas + 43). No anunciar el total sin verificarlo en un cliente.
4. Conectar el barrido a la cadencia del watchdog: el script de servidor
   debe llamar `workflow_verification_sweep` cada corrida (o su
   equivalente interno) y anunciar en el beacon las escaladas
   `B-VERIFICATION-LEASE`. **Esto no está en este repo**: el watchdog
   vive en el servidor; sin ese paso, el mecanismo existe pero nadie lo
   corre solo.
5. Prueba de fuego: misión sonda a verificación, nadie reclama; debe
   reanunciarse sola en la cadencia, escalar al tercer vencimiento y
   recuperarse con un reclamo, sin intervención humana.
6. Rollback: volver al código anterior respaldado y reiniciar; la cola
   con campos nuevos carga en el código viejo solo si se restaura también
   el `queue.json` respaldado, porque el código viejo ignora campos
   desconocidos al cargar pero los pierde al guardar. Restaurar ambos.

## Riesgos y límites honestos

- La identidad del verificador sigue autodeclarada (mismo límite de
  gobierno ya auditado): el lease ordena la espera, no autentica a nadie.
- Si el verificador por defecto no existe como sede viva, las
  verificaciones escalarán en bloque a los tres vencimientos: es la
  señal buscada, pero hay que mirar `verification_escalated` en salud.
- El barrido con `now` futuro (pruebas) deja `last_announced` en el
  futuro; en producción no se pasa `now`.
- Dos herramientas más queman contexto en cada cliente; el perfil de
  fase `verification` las contiene, pero el conteo total sube a 67.
