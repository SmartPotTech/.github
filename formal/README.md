[English](#english) | [Español](#español)

# SmartPotTech Formal Verification

---

<a id="english"></a>

## English

This directory hosts the system-level TLA+ composition, counterexample evidence, and reproducible formal verification suite for the active Stack B platform (`.github`, `SmartPot-API`, `SmartPot-IoT`, `SmartPot-IoT-Python`, `SmartPot-Broker`, `SmartPot-DB`, `SmartPot-Cache`, `SmartPot-AI`, `SmartPot-Trainer`, `SmartPot-DataGenerator`, `SmartPot-MCP`).

### Architecture & Specification Map

| Spec | Owner Repository | Scope | Guarantees / Hypotheses |
|---|---|---|---|
| `CyberPhysicalCommandLoop.tla` | `SmartPot-API` | Command lifecycle (`PENDING` → `SENT` → terminal), partial unique index, EMQX QoS 1, `AckHistory`, 3600 s critical cap, 300 s offline failsafe, watchdog | `G1`, `G3`, `G7`, `G8`, `H1`–`H4` |
| `MqttAuthnKeyRotationAndEviction.tla` | `SmartPot-API` | Delegated HTTP authn, HMAC cache generation fence, key rotation, paginated EMQX kick, retained LWT/capabilities, ordered Gateway shard drain | `G4`, `G5`, `G8`, `H5`–`H7` |
| `AuthSessionMcpAndQuotas.tla` | `SmartPot-API` | JWT sessions vs. Valkey restart/eviction, atomic password reset consume, `pg_advisory_xact_lock` quotas, MCP `READ`/`CONTROL` scopes & redaction | `G4`, `G5`, `H8`–`H11` |
| `TelemetryAgentAndAIResilience.tla` | `SmartPot-API` | `CircuitBreaker` generation + panic defer, `Singleflight`, durable 24 h chemical dosing budget, night UV rest & `Some(0.0)` pH guards, SSE lifecycle, Valkey Lua deadband | `G2`, `G7`, `G8`, `H12`–`H14` |
| `SignedModelHotReload.tla` | `SmartPot-AI` | `trainer_readings` (`security_barrier`), real-only training & erasure, two-file atomic `os.replace`, Ed25519 + BLAKE2b + 16 control cases, atomic `ArcSwap` hot reload, learning-503 breaker isolation | `G5`, `G6`, `G8`, `H15`–`H17` |
| `SmartPotSystem.tla` + `SmartPotSystem_Refinement.tla` | `.github` | Cross-service composition proving global platform guarantees `G1`–`G8` and refinement | `G1`–`G8` |

### Global Platform Guarantees (`G1`–`G8`)

- **`G1_NoUnboundedPhysicalActuation`**: Critical actuators (`WATER_PUMP`, `HUMIDIFIER`) are always bounded by `MAX_DURATION` (3600 s) and shut off on offline cutoff (300 s) or watchdog trip.
- **`G2_NoChemicalOverdose`**: Automatic chemical dosing (`PH_DOSER`, `NUTRIENT_DOSER`) never exceeds 3 doses per 24 h, backed durably by PostgreSQL `commands` even across Valkey restarts.
- **`G3_SingleInFlightCommandPerActuator`**: At most one `PENDING`/`SENT` command per actuator exists at any instant (`commands_one_inflight_per_actuator`).
- **`G4_RevokedCredentialCannotControlOrPublish`**: Rotated/deleted MQTT device keys and revoked/bumped user or MCP tokens cannot retain active cache/control authority.
- **`G5_TenantAndScopeIsolation`**: MQTT ACLs bind strictly to each crop; MCP `READ` tokens never mutate state and never expose `deviceKey`; `smartpot_reader` sees only `trainer_readings` (`REAL` crops, no PII).
- **`G6_NoUntrustedOrCorruptModelInference`**: Under a configured Ed25519 public key, only signed, BLAKE2b-matched, control-case-verified bundles become active via all-or-nothing `ArcSwap`.
- **`G7_BoundedTelemetryAndCommandConsistency`**: Late `EXECUTED` ACKs for `EXPIRED` `ACTIVATE` commands monotonically reconcile actuator state without overwriting immutable command status or shortening newer activations; Valkey Lua deadband never corrupts absent optional metrics into `0.0`.
- **`G8_EventualConvergenceUnderFairness`**: Under weak fairness, in-flight commands resolve, critical actuators turn off, evicted MQTT sessions disconnect, circuit breakers probe after cooldown, and valid exported models reload.

### Running Locally

1. **Full TLC Suite (7 positive/refinement specs + 19 negative mutations):**
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File tools/formal/run-tlc.ps1 -Suite tools/formal/suite.json
   ```
   Or cross-platform with Python 3 and JDK 17+:
   ```bash
   python tools/formal/run_tlc.py --suite tools/formal/suite.json --report formal-report.json
   ```
   `tla2tools.jar` and `CommunityModules-deps.jar` are downloaded automatically on first run and verified against the pinned SHA-256 digests in `tools/formal/manifest.json`.
2. **Code ↔ Spec NDJSON Trace Validation:**
   Set `SMARTPOT_TLA_TRACE_DIR` to an empty directory, run the `tla_trace` tests in `SmartPot-API`, `SmartPot-IoT/tests/host`, `SmartPot-AI`, `SmartPot-MCP`, and `SmartPot-Trainer`, and validate each `.ndjson` trace with `run_tlc.py --spec <Spec>_Trace.tla --trace-file <file>.ndjson --coverage 0 --workers 1`.
3. **Rust Kani Symbolic Proofs & `proptest`:**
   ```bash
   docker build -f tools/formal/Dockerfile.kani -t smartpot-kani:latest tools/formal
   docker run --rm -v "$PWD/../SmartPot-AI:/work" smartpot-kani:latest --output-format terse
   docker run --rm -v "$PWD/../SmartPot-DataGenerator:/work" smartpot-kani:latest --output-format terse
   docker run --rm --entrypoint bash -v "$PWD/../SmartPot-IoT:/repos/iot:ro" smartpot-kani:latest -ec "cargo kani --manifest-path /repos/iot/tests/host/Cargo.toml --target-dir /tmp/kani-iot --output-format terse"
   ```

### Counterexample Evidence

Concrete TLC counterexamples reproduced against pre-fix models (`H1`, `H2`, `H3`, `H5`, `H8`, `H12`, `H13`, `H14`, and `H15`/learning-breaker) are archived in `formal/evidence/`.

---

<a id="español"></a>

## Español

Este directorio contiene la composición TLA+ a nivel de sistema, las evidencias de contraejemplos y la suite reproducible de verificación formal para la plataforma activa Stack B (`.github`, `SmartPot-API`, `SmartPot-IoT`, `SmartPot-IoT-Python`, `SmartPot-Broker`, `SmartPot-DB`, `SmartPot-Cache`, `SmartPot-AI`, `SmartPot-Trainer`, `SmartPot-DataGenerator`, `SmartPot-MCP`).

### Arquitectura y Mapa de Especificaciones

| Especificación | Repositorio | Alcance | Garantías / Hipótesis |
|---|---|---|---|
| `CyberPhysicalCommandLoop.tla` | `SmartPot-API` | Ciclo de vida de comandos (`PENDING` → `SENT` → terminal), índice único parcial, EMQX QoS 1, `AckHistory`, tope crítico de 3600 s, failsafe offline de 300 s y watchdog | `G1`, `G3`, `G7`, `G8`, `H1`–`H4` |
| `MqttAuthnKeyRotationAndEviction.tla` | `SmartPot-API` | Autenticación HTTP delegada, barrera de generación en caché HMAC, rotación de claves, expulsión paginada EMQX, LWT/capacidades retenidas y drenado ordenado del Gateway | `G4`, `G5`, `G8`, `H5`–`H7` |
| `AuthSessionMcpAndQuotas.tla` | `SmartPot-API` | Sesiones JWT ante reinicio/desalojo de Valkey, consumo atómico de recuperación, cuotas con `pg_advisory_xact_lock`, alcances MCP `READ`/`CONTROL` y redacción | `G4`, `G5`, `H8`–`H11` |
| `TelemetryAgentAndAIResilience.tla` | `SmartPot-API` | `CircuitBreaker` con generación y `defer` ante pánico, `Singleflight`, presupuesto químico diario durable en PostgreSQL, descanso nocturno UV y guarda `Some(0.0)` de pH, SSE y Lua en Valkey | `G2`, `G7`, `G8`, `H12`–`H14` |
| `SignedModelHotReload.tla` | `SmartPot-AI` | Vista `trainer_readings` (`security_barrier`), entrenamiento solo `REAL` y borrado, escritura atómica en dos archivos `os.replace`, Ed25519 + BLAKE2b + 16 casos de control, recarga atómica `ArcSwap` y aislamiento de 503 de aprendizaje | `G5`, `G6`, `G8`, `H15`–`H17` |
| `SmartPotSystem.tla` + `SmartPotSystem_Refinement.tla` | `.github` | Composición entre servicios que demuestra las garantías globales `G1`–`G8` y el refinamiento | `G1`–`G8` |

### Garantías Globales de la Plataforma (`G1`–`G8`)

- **`G1_NoUnboundedPhysicalActuation`**: Los actuadores críticos (`WATER_PUMP`, `HUMIDIFIER`) siempre están acotados a `MAX_DURATION` (3600 s) y se apagan ante corte de broker (300 s) o disparo del watchdog.
- **`G2_NoChemicalOverdose`**: La dosificación química automática (`PH_DOSER`, `NUTRIENT_DOSER`) nunca supera 3 dosis cada 24 h, respaldada en la tabla `commands` de PostgreSQL incluso tras reinicios de Valkey.
- **`G3_SingleInFlightCommandPerActuator`**: Existe como máximo una orden `PENDING`/`SENT` por actuador en cualquier instante (`commands_one_inflight_per_actuator`).
- **`G4_RevokedCredentialCannotControlOrPublish`**: Las claves MQTT rotadas/eliminadas y los tokens de usuario o MCP revocados/rotados no conservan autoridad en caché ni control.
- **`G5_TenantAndScopeIsolation`**: Los ACL de MQTT se acotan estrictamente al cultivo; los tokens MCP `READ` nunca mutan estado ni exponen `deviceKey`; `smartpot_reader` solo lee `trainer_readings` (`REAL`, sin PII).
- **`G6_NoUntrustedOrCorruptModelInference`**: Con clave pública Ed25519 configurada, solo paquetes firmados, con BLAKE2b válido y 16 casos de control aprobados se activan mediante `ArcSwap` todo-o-nada.
- **`G7_BoundedTelemetryAndCommandConsistency`**: Un ACK `EXECUTED` tardío para un `ACTIVATE` `EXPIRED` reconcilia el estado del actuador de forma monótona sin mutar el estado terminal del comando ni acortar activaciones posteriores; la función Lua de banda muerta nunca convierte métricas ausentes en `0.0`.
- **`G8_EventualConvergenceUnderFairness`**: Bajo equidad débil, toda orden en vuelo se resuelve, todo actuador crítico se apaga, toda sesión MQTT expulsada se desconecta, el disyuntor vuelve a sondear tras el enfriamiento y los modelos válidos convergen en memoria.

### Ejecución Local

1. **Suite completa de TLC (7 modelos positivos/refinamiento + 19 mutaciones negativas):**
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File tools/formal/run-tlc.ps1 -Suite tools/formal/suite.json
   ```
   O en cualquier plataforma con Python 3 y JDK 17+:
   ```bash
   python tools/formal/run_tlc.py --suite tools/formal/suite.json --report formal-report.json
   ```
   `tla2tools.jar` y `CommunityModules-deps.jar` se descargan automáticamente en la primera corrida y se verifican contra los hashes SHA-256 fijados en `tools/formal/manifest.json`.
2. **Validación de Trazas NDJSON (Código ↔ Especificación):**
   Defina `SMARTPOT_TLA_TRACE_DIR` apuntando a una carpeta limpia, ejecute las pruebas `tla_trace` en `SmartPot-API`, `SmartPot-IoT/tests/host`, `SmartPot-AI`, `SmartPot-MCP` y `SmartPot-Trainer`, y valide cada `.ndjson` con `run_tlc.py --spec <Spec>_Trace.tla --trace-file <archivo>.ndjson --coverage 0 --workers 1`.
3. **Pruebas Simbólicas Kani y `proptest` en Rust:**
   ```bash
   docker build -f tools/formal/Dockerfile.kani -t smartpot-kani:latest tools/formal
   docker run --rm -v "$PWD/../SmartPot-AI:/work" smartpot-kani:latest --output-format terse
   docker run --rm -v "$PWD/../SmartPot-DataGenerator:/work" smartpot-kani:latest --output-format terse
   docker run --rm --entrypoint bash -v "$PWD/../SmartPot-IoT:/repos/iot:ro" smartpot-kani:latest -ec "cargo kani --manifest-path /repos/iot/tests/host/Cargo.toml --target-dir /tmp/kani-iot --output-format terse"
   ```

### Evidencia de Contraejemplos

Los contraejemplos concretos reproducidos por TLC sobre los modelos previos a la remediación (`H1`, `H2`, `H3`, `H5`, `H8`, `H12`, `H13`, `H14` y `H15`/disyuntor de aprendizaje) se conservan en `formal/evidence/`.
