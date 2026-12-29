# Disposable engineering study

Use a new empty directory. These shell commands create small stand-ins for a geometry, mesh and result.

```bash
edna --json init
edna --json project add demo --name Compressor
printf 'baseline' > rotor.step
printf 'mesh' > mesh.dat
printf 'efficiency,0.84' > results.csv
edna --json tag rotor.step --project demo --type geometry
edna --json tag mesh.dat --project demo --type mesh
edna --json tag results.csv --project demo --type result
edna --json link mesh.dat --from rotor.step
edna --json note add rotor.step --project demo --kind decision --text "Baseline selected for comparison"
edna --json run start --tool solver --version 2 --project demo --parameters '{"speed":12000}' --inputs mesh.dat
```

Copy the returned data.id into RUN. In a real study run the solver after recording inputs and tag the files it produced.

```bash
edna run metric "$RUN" efficiency 0.84 --unit 1
edna run finish "$RUN" --status success --outputs results.csv
edna run find --manifest '{"tool":"solver","version":"2","parameters":{"speed":12000},"inputs":["mesh.dat"]}'
edna note add --project demo --kind handover --text "Review mesh sensitivity"
printf 'revised' > mesh.dat
edna impact rotor.step
edna context --project demo
edna verify mesh.dat
```

The run is a reuse candidate before the edit. The final verification reports changed content. Impact identifies the mesh-to-result edge whose input differs from the recorded run. Review results before accepting them.
