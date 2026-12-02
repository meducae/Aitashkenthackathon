import { useId, type ReactNode } from 'react';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './Table.module.css';
import { columnLabel, nextSort, type TableColumn, type TableSort } from './types';
import { useScrollableRegion } from './useScrollableRegion';

export type { SortDirection, TableColumn, TableSort } from './types';

export interface TableProps<Row> {
  /** Required: names the table for everyone. Hide it visually only when a visible heading says the same. */
  caption: ReactNode;
  hideCaption?: boolean;
  columns: readonly TableColumn<Row>[];
  rows: readonly Row[];
  getRowId: (row: Row) => string;
  sort?: TableSort;
  onSortChange?: (sort: TableSort) => void;
  /** auto: a table from 768 px, labelled stacked rows below. table / stacked force one layout. */
  layout?: 'auto' | 'table' | 'stacked';
  /** Header stays visible while the table scrolls inside a height-limited region. */
  stickyHeader?: boolean;
  /** Wide tables: the first column stays put while the rest scrolls sideways. */
  stickyFirstColumn?: boolean;
  /** Marks rows (e.g. the backend's best offer) with a tinted band; pair it with visible text in a cell. */
  isRowHighlighted?: (row: Row) => boolean;
  emptyMessage?: ReactNode;
  className?: string;
}

/**
 * Data table on real table markup. Every cell names its column header (and row header) through `headers`,
 * and explicit ARIA roles keep the table semantics when stacked rows change the CSS display.
 */
export function Table<Row>({
  caption,
  hideCaption = false,
  columns,
  rows,
  getRowId,
  sort,
  onSortChange,
  layout = 'auto',
  stickyHeader = false,
  stickyFirstColumn = false,
  isRowHighlighted,
  emptyMessage,
  className,
}: TableProps<Row>) {
  const t = useTranslations('ds.table');
  const baseId = useId();
  const captionId = `${baseId}-caption`;
  const headerId = (column: TableColumn<Row>) => `${baseId}-col-${column.id}`;
  const { ref, scrollable } = useScrollableRegion<HTMLDivElement>();

  return (
    <div
      ref={ref}
      className={cx(styles.wrapper, className)}
      data-layout={layout}
      data-sticky-header={stickyHeader || undefined}
      data-sticky-column={stickyFirstColumn || undefined}
      {...(scrollable ? { role: 'region', tabIndex: 0, 'aria-labelledby': captionId } : {})}
    >
      <table role="table" className={styles.table}>
        <caption id={captionId} className={styles.caption}>
          {hideCaption ? <VisuallyHidden>{caption}</VisuallyHidden> : caption}
        </caption>
        <thead role="rowgroup" className={styles.head}>
          <tr role="row">
            {columns.map((column) => {
              const sortedHere = sort?.columnId === column.id ? sort.direction : undefined;
              return (
                <th
                  key={column.id}
                  id={headerId(column)}
                  role="columnheader"
                  scope="col"
                  aria-sort={column.sortable ? (sortedHere ?? 'none') : undefined}
                  className={styles.th}
                  data-align={column.numeric ? 'end' : (column.align ?? 'start')}
                  style={column.width ? { width: column.width } : undefined}
                >
                  {column.sortable && onSortChange ? (
                    <button type="button" className={styles.sortButton} onClick={() => onSortChange(nextSort(sort, column.id))}>
                      {column.header}
                      <Icon
                        name={sortedHere === 'ascending' ? 'chevron-up' : sortedHere === 'descending' ? 'chevron-down' : 'sort'}
                        size={16}
                        className={styles.sortIcon}
                      />
                    </button>
                  ) : (
                    column.header
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody role="rowgroup" className={styles.body}>
          {rows.length === 0 ? (
            <tr role="row">
              <td role="cell" colSpan={columns.length} className={styles.empty}>
                {emptyMessage ?? t('empty')}
              </td>
            </tr>
          ) : (
            rows.map((row) => {
              const rowId = getRowId(row);
              const rowHeader = columns.find((column) => column.isRowHeader);
              const rowHeaderId = rowHeader ? `${baseId}-row-${rowId}` : undefined;
              return (
                <tr key={rowId} role="row" className={styles.row} data-highlight={isRowHighlighted?.(row) || undefined}>
                  {columns.map((column) => {
                    const common = {
                      className: styles.cell,
                      'data-align': column.numeric ? 'end' : (column.align ?? 'start'),
                      'data-numeric': column.numeric || undefined,
                    };
                    const content = (
                      <>
                        <span className={styles.stackLabel} aria-hidden="true">
                          {columnLabel(column)}
                        </span>
                        <span className={styles.value}>{column.cell(row)}</span>
                      </>
                    );
                    if (column.isRowHeader) {
                      return (
                        <th key={column.id} id={rowHeaderId} role="rowheader" scope="row" headers={headerId(column)} {...common}>
                          {content}
                        </th>
                      );
                    }
                    const headers = rowHeaderId ? `${headerId(column)} ${rowHeaderId}` : headerId(column);
                    return (
                      <td key={column.id} role="cell" headers={headers} {...common}>
                        {content}
                      </td>
                    );
                  })}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
