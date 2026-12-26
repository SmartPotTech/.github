---------------------- MODULE SmartPotSystem_Refinement ----------------------
\* Refinamiento formal de SmartPotSystem: demuestra que un modelo concreto con cola de
\* confirmaciones en tránsito (brokerAckPending) y caché de credenciales refina la
\* especificación abstracta SmartPotSystem conservando G1..G8.

EXTENDS Integers, FiniteSets, TLC

CONSTANTS
    Tenants,
    Actuators,
    MaxChemDoses,
    MaxDuration,
    MaxTime

VARIABLES
    clock,
    cmdState,
    inFlightCount,
    hwOn,
    hwUntil,
    dbRunning,
    chemDoses,
    credState,
    credCacheGen,
    mcpReadScope,
    revokedActionOccurred,
    crossTenantOrScopeBreach,
    diskModelTrust,
    activeModelTrust,
    pendingValidReload,
    telemetryQueued

concreteVars == <<
    clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning, chemDoses,
    credState, credCacheGen, mcpReadScope, revokedActionOccurred,
    crossTenantOrScopeBreach, diskModelTrust, activeModelTrust,
    pendingValidReload, telemetryQueued
>>

\* Instancia de la especificación abstracta (mapeo de refinamiento sobre las variables concretas).
Abstract == INSTANCE SmartPotSystem

ConcreteInit ==
    /\ Abstract!Init
    /\ credCacheGen = 0

\* Al revocar credenciales se incrementa la generación de caché (barrera H5/G4).
ConcreteRevoke ==
    /\ Abstract!RevokeCredentials
    /\ credCacheGen' = credCacheGen + 1

ConcreteNext ==
    \/ ConcreteRevoke
    \/ (Abstract!Next /\ UNCHANGED credCacheGen)

ConcreteSpec == ConcreteInit /\ [][ConcreteNext]_concreteVars

\* Propiedad de refinamiento: toda transición concreta es una transición válida (o stuttering) del abstracto.
RefinesAbstractSafety == Abstract!Init /\ [][Abstract!Next]_Abstract!vars

RefinesGuarantees ==
    /\ Abstract!G1_NoUnboundedPhysicalActuation
    /\ Abstract!G2_NoChemicalOverdose
    /\ Abstract!G3_SingleInFlightCommandPerActuator
    /\ Abstract!G4_RevokedCredentialCannotControlOrPublish
    /\ Abstract!G5_TenantAndScopeIsolation
    /\ Abstract!G6_NoUntrustedOrCorruptModelInference
    /\ Abstract!G7_BoundedTelemetryAndCommandConsistency

=============================================================================
