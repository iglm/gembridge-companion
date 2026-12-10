# Lease y heartbeat en el modelo — 2026-12-10

Parche preparado con el sí general de Lucas Mateo Tabares Franco
(2026-12-10 16:12 Bogotá). Base: rama
`feat/verification-lease-escalation-2026-12-10` (commit `471ada3`),
porque al prepararlo el despliegue de esa rama a producción seguía en
curso en el servidor (respaldo 16:12 Bogotá, árbol modificado). Este
parche NO se desplegó encima: queda listo en rama
`feat/lease-heartbeat-model-2026-12-10` para desplegar después de que
cierre ese despliegue y la salud quede verde.

## Qué cambia

- Campos de primera clase en `MissionItem`: `claimed_by`,
  `heartbeat_at`, `lease_expires_at`, `size_class`, `progress`
  ({done,total,note,updated_at}) y `last_checkpoint`
  ({at,progress,note,paths}), sincronizados con el dict legado
  `claim_lease` para compatibilidad con cola, beacon y watchdog.
  Archivos de cola viejos cargan igual y rellenan los campos desde
  `claim_lease`.
- TTL por defecto según `size_class`: sonda 15 min, S 45 min, M 2 h,
  L/XL 6 h (XL marca `must_split` en el dossier). `ttl_seconds`
  explícito sigue mandando. `size_class` se acepta al crear la misión.
- `workflow_mission_heartbeat` (herramienta existente, conteo no
  cambia: 43) acepta `progress`/`progress_done`/`progress_total` y
  `checkpoint`/`checkpoint_note`; lease vivo ajeno no se roba, lease
  vencido se puede tomar y queda declarado en el historial.
- Rechazo de entrega zombi: misión reclamada solo la somete a
  verificación su reclamante y con lease vivo; lease vencido exige
  heartbeat/reclamo antes de someter. Misiones sin reclamo (legado o
  manuales) conservan el comportamiento anterior.
- Autoaprobación rechazada también por reclamante: completar, rechazar
  y reclamar la verificación exigen alguien distinto del productor
  (`owner`) y del reclamante (`claimed_by`); la asignación automática
  de verificador tampoco cae en el reclamante.
- Dossier con `claimed_by`, `heartbeat_at`, `lease_expires_at`,
  `size_class`, `lease_ttl_seconds`, `must_split`, `progress`,
  `last_checkpoint` y `report_paths`. Salud de lote expone los mismos
  campos.

## Pruebas

Suite completa en verde: 103 pruebas (96 de la base + 7 nuevas en
`tests/test_lease_heartbeat_model.py`): campos y TTL por clase,
relleno desde cola vieja, entrega zombi por actor equivocado y por
lease vencido con recuperación por heartbeat, reclamante que no se
autoaprueba ni reclama su verificación, toma de lease vencido
declarada, clase desconocida rechazada, conteo de herramientas igual.

## Secuencia exacta de despliegue (después del lease de verificación)

1. Confirmar cerrado el despliegue de
   `feat/verification-lease-escalation-2026-12-10` y salud verde:
   metadatos OAuth 200, `/mcp` sin credenciales 401, beacon vigente,
   cola íntegra, conteo 43 verificado en cliente.
2. Respaldo fechado de cola y código del companion en el servidor.
3. Desplegar esta rama sobre esa base, sin perder emparejamientos ni
   misiones vivas. El conteo de herramientas no cambia (43), así que
   la caché del hub no necesita invalidación por conteo; si se
   invalida igual, verificar 43 antes de anunciar.
4. Salud después: mismos chequeos, cola sin misiones perdidas ni
   duplicadas, watchdog corriendo.
5. Prueba de fuego: sonda reclamada, heartbeat con progreso, lease
   vencido a propósito, sometimiento rechazado como zombi, heartbeat
   y sometimiento aceptado, verificador distinto del reclamante.

Rollback: restaurar el respaldo fechado del paso 2 y reiniciar el
companion; la cola es compatible hacia atrás porque los campos nuevos
son opcionales y `claim_lease` se sigue escribiendo.
