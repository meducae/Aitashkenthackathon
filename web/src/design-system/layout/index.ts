/**
 * Layout primitives. General: Stack, Cluster, Grid, Container. Workspace (directive 08): PageGrid with Region for
 * asymmetric analytical regions, Panel on four levels (primary, secondary, utility, inspector; `simulated` for
 * simulation output), KpiStrip with Kpi, and WithInspector with Inspector for evidence beside the analysis. Detail
 * opened on demand uses the Drawer (a side sheet, a bottom sheet under 768 px), re-exported here.
 */
export * from './Cluster';
export * from './Container';
export * from './Grid';
export * from './Inspector';
export * from './KpiStrip';
export * from './PageGrid';
export * from './Panel';
export * from './Stack';
export * from './space';
export { Drawer, type DrawerProps } from '../components/Drawer';
