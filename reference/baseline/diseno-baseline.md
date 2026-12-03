# Baseline 0a — fixture de medición

> Fixture, no feature de producto. Existe para que la Etapa 0a mida un run
> completo de `/hands` sobre un repo real sin inventar trabajo. No se mergea:
> el harness borra el worktree al terminar.

## Norte

Medir el tiempo de pared de un run de `/hands` y la evidencia que deja su gate.
La unidad medida es un cambio pequeño y verificable sin ambigüedad: un módulo
puro en el crate `domain` con su test. El cambio no aporta producto; aporta una
tarea acotada que se puede comprobar con un comando.

Invariantes:

- Un fichero nuevo y una línea en `crates/domain/src/lib.rs`. Nada más.
- Sin dependencias nuevas.
- El test corre sin base de datos ni servicios.
- Sin commits ni push: el harness mide y borra el worktree.

Límites:

- No mide calidad de diseño, cobertura ni coste por cambio aceptado.
- El agente no compila ni ejecuta tests: el harness corre el test después para
  que la fase de build sea comparable entre corridas.
- El worktree comparte `CARGO_TARGET_DIR` con el repo para no pagar una
  compilación completa en cada corrida.

## Detailed Implementation Plan

### t1 — módulo `baseline_probe`

Crear `crates/domain/src/baseline_probe.rs` con este contenido:

```rust
//! Sonda de medición del baseline 0a. Sin lógica de negocio.

/// Devuelve el valor recibido. La identidad hace trivial el test.
pub fn baseline_probe(value: u32) -> u32 {
    value
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn baseline_probe_devuelve_el_mismo_valor() {
        assert_eq!(baseline_probe(7), 7);
    }
}
```

Declarar el módulo en `crates/domain/src/lib.rs`, en orden alfabético con los
demás:

```rust
pub mod baseline_probe;
```

Aceptación:

- `cargo test -p domain baseline_probe` termina con al menos 1 test pasado y 0
  fallidos.
- El worktree tiene exactamente dos ficheros modificados: el nuevo módulo y
  `lib.rs`.
