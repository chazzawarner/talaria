# 1. Python for reference mathematics, Rust only for the viewer

**Superseded by [ADR 10](0010-library-first.md), 2026-12-23.** Still true: Python is the
reference implementation. The performance argument stands; the reason for Rust is the product.

A guidance solve takes about 40 ms, most of it inside Clarabel, which is already Rust. A Rust
guidance package would buy little today and cost a parity suite. The workspace is Python 3.13,
managed by uv.

Revisit when closed-loop replanning or Monte Carlo is limited by solve time, or guidance must run
without Python. Start then from Clarabel.rs and `samutoljamo/g-fold` (MIT), tested against this
package.
