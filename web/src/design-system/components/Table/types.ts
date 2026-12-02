import type { ReactNode } from 'react';

export interface TableColumn<Row> {
  id: string;
  /** Visible column header. */
  header: ReactNode;
  /** Plain-text name used as the label in stacked rows; defaults to `header` when that is a string. */
  label?: string;
  cell: (row: Row) => ReactNode;
  align?: 'start' | 'center' | 'end';
  /** Amounts, quantities, counts: right-aligned with tabular numerals. Put the unit in the header or a span. */
  numeric?: boolean;
  /** Renders the header as a sort button; the caller sorts (or asks the backend to). */
  sortable?: boolean;
  /** This column's cells are row headers (th scope="row"), e.g. the counterparty. */
  isRowHeader?: boolean;
  /** CSS width hint for the column in table layout ("8rem", "20%"). */
  width?: string;
}

export type SortDirection = 'ascending' | 'descending';

export interface TableSort {
  columnId: string;
  direction: SortDirection;
}

/** Next sort when a header is pressed: a new column starts ascending, the same column flips. */
export function nextSort(current: TableSort | undefined, columnId: string): TableSort {
  if (current?.columnId !== columnId) return { columnId, direction: 'ascending' };
  return { columnId, direction: current.direction === 'ascending' ? 'descending' : 'ascending' };
}

export function columnLabel<Row>(column: TableColumn<Row>): string {
  if (column.label) return column.label;
  if (typeof column.header === 'string') return column.header;
  throw new Error(`Table column "${column.id}" needs a plain-text label for stacked rows.`);
}
