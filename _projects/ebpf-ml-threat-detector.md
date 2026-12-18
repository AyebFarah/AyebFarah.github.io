---
title: "eBPF ML Threat Detector"
order: 1
featured: false
flag: "Personal / internship project, ongoing"
github: "https://github.com/AyebFarah/ebpf-ml-threat-detector"
tags: [eBPF, Tetragon, SQLAlchemy, Python, "Machine Learning", "MITRE ATT&CK"]
excerpt: >-
  An end-to-end pipeline that watches a Linux host at the kernel level,
  correlates the resulting telemetry into per-connection records, and feeds
  a tiered detection system, from lightweight statistical classifiers up to
  graph-based and contextual analysis of flagged events.
pipeline:
  - "Collectors (eBPF/Tetragon)"
  - "→ Normalizer"
  - "→ Correlator"
  - "→ SQLAlchemy repositories"
  - "→ SQLite"
highlights:
  - "Kernel-level collectors for process, DNS, TLS, TCP, HTTP, SSH, file, and privilege events via Tetragon."
  - "Deterministic deduplication and a composite-indexed schema built for fast time-windowed queries."
  - "An isolated two-VM attack lab emulating 8 MITRE ATT&CK techniques for labeled, ground-truth data."
---

<div class="lang-en">
<p>An end-to-end pipeline that watches a Linux host at the kernel level, correlates the resulting telemetry into per-connection records, and feeds a tiered detection system, from lightweight statistical classifiers up to graph-based and contextual analysis of flagged events.</p>
<p>The system is built around a clear separation of concerns: eBPF/Tetragon collectors capture raw kernel events, a normalizer and correlator turn them into unified per-connection records, and a SQLAlchemy-backed persistence layer stores everything for downstream feature extraction and model training.</p>
</div>
<div class="lang-fr">
<p>Pipeline de bout en bout qui observe un hôte Linux au niveau du noyau, corrèle la télémétrie en enregistrements par connexion, puis alimente un détecteur à plusieurs niveaux, des classifieurs statistiques jusqu'à l'analyse par graphes et par contexte des événements signalés.</p>
<p>Le système sépare clairement les rôles : les collecteurs eBPF/Tetragon capturent les événements bruts du noyau, un normaliseur et un corrélateur les transforment en enregistrements unifiés par connexion, et une couche de persistance SQLAlchemy conserve le tout pour l'extraction de caractéristiques et l'entraînement des modèles.</p>
</div>
