------------------ MODULE SmartPotSystem_Mut_RevokedCredControl ------------------
\* Mutación negativa a nivel de sistema (G4): permite despachar comandos con credencial revocada.

EXTENDS SmartPotSystem

DispatchWithoutRevocationCheck(a) ==
    /\ clock <= MaxTime - MaxDuration
    /\ credState = "REVOKED"
    /\ revokedActionOccurred' = TRUE
    /\ UNCHANGED <<clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, credState, mcpReadScope, crossTenantOrScopeBreach,
                   diskModelTrust, activeModelTrust, pendingValidReload, telemetryQueued>>

NextMut ==
    \/ RevokeCredentials
    \/ \E a \in Actuators : DispatchWithoutRevocationCheck(a)
    \/ TerminalIdle

SpecMut == Init /\ [][NextMut]_vars

=============================================================================
