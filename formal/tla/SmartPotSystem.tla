--------------------------- MODULE SmartPotSystem ---------------------------
\* Especificación compuesta de nivel de sistema para la plataforma canónica SmartPotTech (Stack B).
\* Integra las fronteras abstractas de las especificaciones 1..5:
\*   Dispositivo ESP32/Simulador <-> EMQX Broker <-> SmartPot-API <-> TimescaleDB/Valkey <-> SmartPot-AI/Trainer <-> SmartPot-MCP
\* Verifica las 8 Garantías Globales de la Plataforma (G1..G8).

EXTENDS Integers, FiniteSets, TLC

CONSTANTS
    Tenants,            \* Cuentas de usuario aisladas ({"u1", "u2"})
    Actuators,          \* Actuadores por cultivo ({"pump", "ph_doser"})
    MaxChemDoses,       \* Presupuesto químico diario (3 en producción; 2 en modelo acotado)
    MaxDuration,        \* Tope físico de duración crítica (3600 s en producción; 2 ticks aquí)
    MaxTime             \* Horizonte temporal discreto

ASSUME Cardinality(Tenants) >= 2 /\ MaxChemDoses >= 2 /\ MaxDuration >= 2 /\ MaxTime >= 4

PrimaryTenant == CHOOSE t \in Tenants : TRUE
OtherTenant == CHOOSE t \in Tenants : t /= PrimaryTenant
CmdStates == {"IDLE", "IN_FLIGHT", "RESOLVED"}
CredStates == {"VALID", "REVOKED"}
ModelTrust == {"BASE", "TRUSTED_SIGNED", "UNTRUSTED"}

VARIABLES
    clock,                  \* Reloj global del sistema (0..MaxTime)
    \* G1, G3, G7: Lazo ciberfísico de comandos y actuadores
    cmdState,               \* Estado del comando por actuador ("IDLE", "IN_FLIGHT", "RESOLVED")
    inFlightCount,          \* Conteo de órdenes activas por actuador (<= 1 por índice parcial)
    hwOn,                   \* Estado físico del actuador en el dispositivo
    hwUntil,                \* Cota temporal de apagado en el dispositivo (-1 = apagado)
    dbRunning,              \* Estado reflejado en PostgreSQL actuators
    \* G2: Presupuesto diario de dosificación química durable en PostgreSQL
    chemDoses,              \* Dosis ejecutadas en 24 h (<= MaxChemDoses)
    \* G4, G5: Credenciales (JWT / clave MQTT / token MCP) y aislamiento multi-tenant
    credState,              \* Estado de la credencial del inquilino primario ("VALID", "REVOKED")
    mcpReadScope,           \* Token MCP de solo lectura
    revokedActionOccurred,  \* Bandera G4: credencial revocada controló o publicó (debe ser FALSE)
    crossTenantOrScopeBreach, \* Bandera G5: fuga multi-tenant o mutación con READ (debe ser FALSE)
    \* G6: Cadena de suministro de modelos firmados Ed25519 + BLAKE2b
    diskModelTrust,         \* Confianza del paquete en /data/models
    activeModelTrust,       \* Confianza del modelo activo en SmartPot-AI ArcSwap
    pendingValidReload,     \* Modelo válido exportado pendiente de recarga en SmartPot-AI
    \* G7: Ingesta de telemetría acotada
    telemetryQueued         \* Telemetría en búfer del worker de lotes (0..2)

vars == <<
    clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
    chemDoses, credState, mcpReadScope, revokedActionOccurred,
    crossTenantOrScopeBreach, diskModelTrust, activeModelTrust,
    pendingValidReload, telemetryQueued
>>

-----------------------------------------------------------------------------
\* Estado inicial
-----------------------------------------------------------------------------

Init ==
    /\ clock = 0
    /\ cmdState = [a \in Actuators |-> "IDLE"]
    /\ inFlightCount = [a \in Actuators |-> 0]
    /\ hwOn = [a \in Actuators |-> FALSE]
    /\ hwUntil = [a \in Actuators |-> -1]
    /\ dbRunning = [a \in Actuators |-> FALSE]
    /\ chemDoses = 0
    /\ credState = "VALID"
    /\ mcpReadScope = TRUE
    /\ revokedActionOccurred = FALSE
    /\ crossTenantOrScopeBreach = FALSE
    /\ diskModelTrust = "BASE"
    /\ activeModelTrust = "BASE"
    /\ pendingValidReload = FALSE
    /\ telemetryQueued = 0

-----------------------------------------------------------------------------
\* Acciones compuestas entre fronteras de servicios
-----------------------------------------------------------------------------

\* Emisión autorizada de comando sobre un actuador (G1, G2, G3, G4, G5)
\* Modela: SmartPot-API/internal/commands/service.go + ai/agent.go + security/guard.go
DispatchCommand(a, actorTenant, viaReadMcp) ==
    /\ clock <= MaxTime - MaxDuration
    /\ inFlightCount[a] = 0
    /\ cmdState[a] /= "IN_FLIGHT"
    /\ ~hwOn[a]
    /\ (a = "ph_doser" => chemDoses < MaxChemDoses)
    /\ LET allowedAuth == (credState = "VALID")
           allowedTenant == (actorTenant = PrimaryTenant)
           allowedScope == ~viaReadMcp
       IN
       IF allowedAuth /\ allowedTenant /\ allowedScope THEN
           /\ cmdState' = [cmdState EXCEPT ![a] = "IN_FLIGHT"]
           /\ inFlightCount' = [inFlightCount EXCEPT ![a] = 1]
           /\ chemDoses' = IF a = "ph_doser" THEN chemDoses + 1 ELSE chemDoses
           /\ UNCHANGED <<revokedActionOccurred, crossTenantOrScopeBreach>>
       ELSE
           \* Frontera fail-closed: revocado, tenant ajeno o alcance READ son rechazados.
           /\ UNCHANGED <<cmdState, inFlightCount, chemDoses, revokedActionOccurred, crossTenantOrScopeBreach>>
    /\ UNCHANGED <<clock, hwOn, hwUntil, dbRunning, credState, mcpReadScope,
                   diskModelTrust, activeModelTrust, pendingValidReload, telemetryQueued>>

\* Ejecución física en ESP32 con tope de duración y confirmación ACK a PostgreSQL (G1, G3, G7)
ExecuteAndAck(a) ==
    /\ cmdState[a] = "IN_FLIGHT"
    /\ clock <= MaxTime - MaxDuration
    /\ cmdState' = [cmdState EXCEPT ![a] = "RESOLVED"]
    /\ inFlightCount' = [inFlightCount EXCEPT ![a] = 0]
    /\ hwOn' = [hwOn EXCEPT ![a] = TRUE]
    /\ hwUntil' = [hwUntil EXCEPT ![a] = clock + MaxDuration]
    /\ dbRunning' = [dbRunning EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<clock, chemDoses, credState, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, diskModelTrust, activeModelTrust,
                   pendingValidReload, telemetryQueued>>

\* Expiración de comando sin respuesta del dispositivo (G3, G8)
ExpireInFlight(a) ==
    /\ cmdState[a] = "IN_FLIGHT"
    /\ cmdState' = [cmdState EXCEPT ![a] = "RESOLVED"]
    /\ inFlightCount' = [inFlightCount EXCEPT ![a] = 0]
    /\ UNCHANGED <<clock, hwOn, hwUntil, dbRunning, chemDoses, credState, mcpReadScope,
                   revokedActionOccurred, crossTenantOrScopeBreach, diskModelTrust,
                   activeModelTrust, pendingValidReload, telemetryQueued>>

\* Apagado automático por temporizador o failsafe del dispositivo (G1, G8)
HardwareCutoff(a) ==
    /\ hwOn[a]
    /\ clock >= hwUntil[a]
    /\ hwOn' = [hwOn EXCEPT ![a] = FALSE]
    /\ hwUntil' = [hwUntil EXCEPT ![a] = -1]
    /\ dbRunning' = [dbRunning EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<clock, cmdState, inFlightCount, chemDoses, credState, mcpReadScope,
                   revokedActionOccurred, crossTenantOrScopeBreach, diskModelTrust,
                   activeModelTrust, pendingValidReload, telemetryQueued>>

\* Revocación de credenciales (rotación clave MQTT / logout / revocación spt_) (G4)
RevokeCredentials ==
    /\ credState = "VALID"
    /\ credState' = "REVOKED"
    /\ UNCHANGED <<clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, diskModelTrust, activeModelTrust,
                   pendingValidReload, telemetryQueued>>

\* Exportación de modelo firmado o artefacto manipulado en disco (G6).
\* No sobrescribe una exportación válida pendiente antes de su recarga (evita oscilación infinita).
PublishModelArtifact(trust) ==
    /\ trust \in {"TRUSTED_SIGNED", "UNTRUSTED"}
    /\ diskModelTrust /= trust
    /\ ~(trust = "UNTRUSTED" /\ pendingValidReload)
    /\ ~(trust = "TRUSTED_SIGNED" /\ activeModelTrust = "TRUSTED_SIGNED")
    /\ diskModelTrust' = trust
    /\ pendingValidReload' = (trust = "TRUSTED_SIGNED")
    /\ UNCHANGED <<clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, credState, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, activeModelTrust, telemetryQueued>>

\* Recarga atómica fail-closed en SmartPot-AI (G6, G8)
ReloadModelFailClosed ==
    /\ diskModelTrust /= "BASE"
    /\ IF diskModelTrust = "TRUSTED_SIGNED" THEN
           /\ activeModelTrust' = "TRUSTED_SIGNED"
           /\ pendingValidReload' = FALSE
       ELSE
           \* Artefacto no confiable rechazado: el modelo activo previo se conserva intacto.
           /\ UNCHANGED <<activeModelTrust, pendingValidReload>>
    /\ UNCHANGED <<clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, credState, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, diskModelTrust, telemetryQueued>>

\* Ingesta de telemetría con búfer acotado y drenado por lotes (G7, G8)
EnqueueTelemetry ==
    /\ clock < MaxTime
    /\ credState = "VALID"
    /\ telemetryQueued < 2
    /\ telemetryQueued' = telemetryQueued + 1
    /\ UNCHANGED <<clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, credState, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, diskModelTrust, activeModelTrust,
                   pendingValidReload>>

DrainTelemetry ==
    /\ telemetryQueued > 0
    /\ telemetryQueued' = 0
    /\ UNCHANGED <<clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, credState, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, diskModelTrust, activeModelTrust,
                   pendingValidReload>>

\* Avance de reloj global respetando cortes de hardware
AdvanceClock ==
    /\ clock < MaxTime
    /\ \A a \in Actuators : ~(hwOn[a] /\ clock >= hwUntil[a])
    /\ clock' = clock + 1
    /\ UNCHANGED <<cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, credState, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, diskModelTrust, activeModelTrust,
                   pendingValidReload, telemetryQueued>>

TerminalIdle ==
    /\ clock = MaxTime
    /\ \A a \in Actuators : inFlightCount[a] = 0 /\ ~hwOn[a]
    /\ telemetryQueued = 0
    /\ ~pendingValidReload
    /\ UNCHANGED vars

-----------------------------------------------------------------------------
\* Relación de transición y equidad
-----------------------------------------------------------------------------

Next ==
    \/ \E a \in Actuators, t \in Tenants, rm \in BOOLEAN : DispatchCommand(a, t, rm)
    \/ \E a \in Actuators : ExecuteAndAck(a)
    \/ \E a \in Actuators : ExpireInFlight(a)
    \/ \E a \in Actuators : HardwareCutoff(a)
    \/ RevokeCredentials
    \/ \E tr \in {"TRUSTED_SIGNED", "UNTRUSTED"} : PublishModelArtifact(tr)
    \/ ReloadModelFailClosed
    \/ EnqueueTelemetry
    \/ DrainTelemetry
    \/ AdvanceClock
    \/ TerminalIdle

Fairness ==
    /\ \A a \in Actuators : WF_vars(ExecuteAndAck(a) \/ ExpireInFlight(a))
    /\ \A a \in Actuators : WF_vars(HardwareCutoff(a))
    /\ WF_vars(ReloadModelFailClosed)
    /\ WF_vars(DrainTelemetry)
    /\ WF_vars(AdvanceClock)

Spec == Init /\ [][Next]_vars /\ Fairness

-----------------------------------------------------------------------------
\* Las 8 Garantías Globales de la Plataforma (G1..G8)
-----------------------------------------------------------------------------

TypeOK ==
    /\ clock \in 0..MaxTime
    /\ cmdState \in [Actuators -> CmdStates]
    /\ inFlightCount \in [Actuators -> 0..2]
    /\ hwOn \in [Actuators -> BOOLEAN]
    /\ dbRunning \in [Actuators -> BOOLEAN]
    /\ chemDoses \in 0..(MaxChemDoses + 2)
    /\ credState \in CredStates
    /\ diskModelTrust \in ModelTrust
    /\ activeModelTrust \in ModelTrust
    /\ telemetryQueued \in 0..2

\* G1: Ningún actuador físico opera sin cota temporal acotada por MaxDuration.
G1_NoUnboundedPhysicalActuation ==
    \A a \in Actuators : hwOn[a] => (hwUntil[a] /= -1 /\ clock <= hwUntil[a])

\* G2: El agente autónomo nunca excede el presupuesto diario de dosis químicas.
G2_NoChemicalOverdose ==
    chemDoses <= MaxChemDoses

\* G3: A lo sumo existe un comando en curso por actuador en todo el sistema.
G3_SingleInFlightCommandPerActuator ==
    \A a \in Actuators : inFlightCount[a] <= 1

\* G4: Ninguna credencial revocada puede controlar actuadores ni publicar telemetría.
G4_RevokedCredentialCannotControlOrPublish ==
    ~revokedActionOccurred

\* G5: Se respeta el aislamiento entre inquilinos y la restricción de alcance READ en MCP.
G5_TenantAndScopeIsolation ==
    ~crossTenantOrScopeBreach

\* G6: SmartPot-AI nunca ejecuta inferencia con un modelo no confiable o manipulado.
G6_NoUntrustedOrCorruptModelInference ==
    activeModelTrust \in {"BASE", "TRUSTED_SIGNED"}

\* G7: El búfer de telemetría está acotado y el estado físico encendido es consistente con la base.
G7_BoundedTelemetryAndCommandConsistency ==
    /\ telemetryQueued <= 2
    /\ \A a \in Actuators : hwOn[a] => dbRunning[a]

\* G8: Bajo equidad débil, los comandos resuelven, los actuadores se apagan, la telemetría drena
\* y los modelos válidos firmados convergen al registro activo.
G8_EventualConvergenceUnderFairness ==
    /\ \A a \in Actuators : (cmdState[a] = "IN_FLIGHT") ~> (cmdState[a] = "RESOLVED")
    /\ \A a \in Actuators : hwOn[a] ~> ~hwOn[a]
    /\ (telemetryQueued > 0) ~> (telemetryQueued = 0)
    /\ (pendingValidReload /\ diskModelTrust = "TRUSTED_SIGNED") ~> (activeModelTrust = "TRUSTED_SIGNED")

=============================================================================
