------------------ MODULE SmartPotSystem_Mut_UntrustedModelLoad ------------------
\* Mutación negativa a nivel de sistema (G6): carga modelos no firmados o manipulados en SmartPot-AI.

EXTENDS SmartPotSystem

ReloadWithoutVerification ==
    /\ diskModelTrust = "UNTRUSTED"
    /\ activeModelTrust' = "UNTRUSTED"
    /\ UNCHANGED <<clock, cmdState, inFlightCount, hwOn, hwUntil, dbRunning,
                   chemDoses, credState, mcpReadScope, revokedActionOccurred,
                   crossTenantOrScopeBreach, diskModelTrust, pendingValidReload,
                   telemetryQueued>>

NextMut ==
    \/ \E tr \in {"TRUSTED_SIGNED", "UNTRUSTED"} : PublishModelArtifact(tr)
    \/ ReloadWithoutVerification
    \/ TerminalIdle

SpecMut == Init /\ [][NextMut]_vars

=============================================================================
