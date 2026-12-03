// @vitest-environment jsdom
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';

import { renderWithRouter } from '../../testing/render';
import { Table, type TableColumn, type TableSort } from '.';

interface OfferRow {
  id: string;
  seller: string;
  price: string;
  quantity: string;
}

const ROWS: OfferRow[] = [
  { id: 's17', seller: 'Sotuvchi S-17', price: '950 000', quantity: '20' },
  { id: 's04', seller: 'Sotuvchi S-04', price: '935 000', quantity: '18' },
];

const COLUMNS: TableColumn<OfferRow>[] = [
  { id: 'seller', header: 'Sotuvchi', cell: (row) => row.seller, isRowHeader: true },
  { id: 'price', header: 'Narx, soʻm/t', cell: (row) => row.price, numeric: true, sortable: true },
  { id: 'quantity', header: <abbr title="tonna">Miqdor, t</abbr>, label: 'Miqdor, tonna', cell: (row) => row.quantity, numeric: true },
];

function referenced(cell: HTMLElement): HTMLElement[] {
  return (cell.getAttribute('headers') ?? '').split(' ').map((id) => {
    const target = document.getElementById(id);
    if (!target) throw new Error(`headers points at a missing element #${id}`);
    return target;
  });
}

describe('Table', () => {
  it('in stacked mode every cell stays tied to its column header and its row header', () => {
    renderWithRouter(<Table caption="Takliflar" columns={COLUMNS} rows={ROWS} getRowId={(row) => row.id} layout="stacked" />);

    const table = screen.getByRole('table', { name: 'Takliflar' });
    const columnHeaders = within(table).getAllByRole('columnheader');
    expect(columnHeaders).toHaveLength(3);

    const bodyRows = within(table).getAllByRole('row').slice(1);
    expect(bodyRows).toHaveLength(2);
    for (const row of bodyRows) {
      const rowHeader = within(row).getByRole('rowheader');
      expect(referenced(rowHeader)).toEqual([columnHeaders[0]]);

      within(row)
        .getAllByRole('cell')
        .forEach((cell, index) => {
          const [columnHeader, ownRowHeader] = referenced(cell);
          expect(columnHeader).toBe(columnHeaders[index + 1]);
          expect(ownRowHeader).toBe(rowHeader);
          // The visible stacked label repeats the header for sighted users only; the header association speaks.
          const label = cell.querySelector('[aria-hidden="true"]');
          expect(label?.textContent).toBe(['Narx, soʻm/t', 'Miqdor, tonna'][index]);
        });
    }
  });

  it('marks numeric columns for right alignment and tabular figures', () => {
    renderWithRouter(<Table caption="Takliflar" columns={COLUMNS} rows={ROWS} getRowId={(row) => row.id} />);

    const priceHeader = screen.getByRole('columnheader', { name: /Narx/ });
    expect(priceHeader.getAttribute('data-align')).toBe('end');
    expect(screen.getByRole('cell', { name: '950 000' }).getAttribute('data-numeric')).toBe('true');
  });

  it('exposes the sort state on the header and cycles it on press', async () => {
    const user = userEvent.setup();
    function Sortable() {
      const [sort, setSort] = useState<TableSort | undefined>();
      return <Table caption="Takliflar" columns={COLUMNS} rows={ROWS} getRowId={(row) => row.id} sort={sort} onSortChange={setSort} />;
    }
    renderWithRouter(<Sortable />);
    const header = screen.getByRole('columnheader', { name: /Narx/ });
    expect(header.getAttribute('aria-sort')).toBe('none');

    await user.click(within(header).getByRole('button', { name: /Narx/ }));
    expect(header.getAttribute('aria-sort')).toBe('ascending');
    await user.click(within(header).getByRole('button', { name: /Narx/ }));
    expect(header.getAttribute('aria-sort')).toBe('descending');
    expect(screen.getByRole('columnheader', { name: 'Sotuvchi' }).hasAttribute('aria-sort')).toBe(false);
  });

  it('says so when there are no rows instead of rendering an empty grid', () => {
    renderWithRouter(<Table caption="Takliflar" columns={COLUMNS} rows={[]} getRowId={(row) => row.id} />);

    const cell = screen.getByRole('cell', { name: 'Maʼlumot yoʻq.' });
    expect(cell.getAttribute('colspan')).toBe('3');
  });

  it('refuses a column without a plain-text label for stacked rows', () => {
    const bad: TableColumn<OfferRow>[] = [{ id: 'x', header: <span>Narx</span>, cell: (row) => row.price }];

    expect(() => renderWithRouter(<Table caption="T" columns={bad} rows={ROWS} getRowId={(row) => row.id} />)).toThrow(
      /plain-text label/,
    );
  });
});
