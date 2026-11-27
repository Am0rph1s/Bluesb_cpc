;; ============================================================
;; enemy_flip_lut.s - FITXER HISTORIC (NO ENLLACAT)
;; ------------------------------------------------------------
;; Abans definia _s_flip_lut (256 B a _DATA del banc C6). El flip Mode 0
;; actual es calcula inline a _en2_flip_cell (swap de pixels interleaved),
;; sense LUT ni buffer de flip. Aquest fitxer es conserva com a referencia,
;; pero tools/build.py NO l'inclou a ENEMY_ASM_SOURCES.
;; ============================================================
    .module enemy_flip_lut
