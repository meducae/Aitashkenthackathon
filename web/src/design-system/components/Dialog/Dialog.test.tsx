// @vitest-environment jsdom
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { renderWithRouter } from '../../testing/render';
import { Button } from '../Button';
import { ConfirmDialog, type ConfirmFailure } from '../ConfirmDialog';
import { Dialog } from '.';

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('Dialog', () => {
  it('moves focus inside, keeps Tab inside, closes on Esc and returns focus to the trigger', async () => {
    const user = userEvent.setup();
    renderWithRouter(
      <Dialog title="Skrining tafsilotlari" trigger={<Button>Tafsilotlar</Button>} footer={(close) => <Button onPress={close}>Tushunarli</Button>}>
        <p>Sement narxlari 12 ta viloyat boʻyicha solishtiriladi.</p>
      </Dialog>,
    );
    const trigger = screen.getByRole('button', { name: 'Tafsilotlar' });

    await user.click(trigger);
    const dialog = screen.getByRole('dialog', { name: 'Skrining tafsilotlari' });
    expect(dialog.contains(document.activeElement)).toBe(true);

    for (let step = 0; step < 4; step += 1) {
      await user.tab();
      expect(dialog.contains(document.activeElement)).toBe(true);
    }

    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull();
    // React Aria restores focus on the next animation frame.
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });

  it('closes from its own action and restores focus', async () => {
    const user = userEvent.setup();
    renderWithRouter(
      <Dialog title="Tafsilotlar" trigger={<Button>Ochish</Button>} footer={(close) => <Button onPress={close}>Tushunarli</Button>}>
        <p>Matn</p>
      </Dialog>,
    );

    await user.click(screen.getByRole('button', { name: 'Ochish' }));
    await user.click(screen.getByRole('button', { name: 'Tushunarli' }));

    expect(screen.queryByRole('dialog')).toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Ochish' })));
  });
});

function SendFlow({ onConfirm }: { onConfirm: () => Promise<ConfirmFailure | void> }) {
  const [open, setOpen] = useState(true);
  return (
    <>
      <p>{open ? 'ochiq' : 'yopiq'}</p>
      <ConfirmDialog
        title="Hisobotni yuborasizmi?"
        consequence="Hisobot tanlangan qabul qiluvchilarga yuboriladi."
        confirmLabel="Hisobotni yuborish"
        cancelLabel="Ortga"
        isOpen={open}
        onOpenChange={setOpen}
        onConfirm={onConfirm}
      />
    </>
  );
}

describe('ConfirmDialog', () => {
  it('locks itself while the backend works and closes only after success', async () => {
    const user = userEvent.setup();
    const request = deferred<void>();
    renderWithRouter(<SendFlow onConfirm={() => request.promise} />);
    const dialog = screen.getByRole('alertdialog', { name: 'Hisobotni yuborasizmi?' });

    await user.click(within(dialog).getByRole('button', { name: 'Hisobotni yuborish' }));

    expect(within(dialog).getByRole('button', { name: 'Hisobotni yuborish' }).getAttribute('aria-busy')).toBe('true');
    expect(within(dialog).getByRole<HTMLButtonElement>('button', { name: 'Ortga' }).disabled).toBe(true);
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('alertdialog')).not.toBeNull();

    await act(async () => request.resolve());
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(screen.queryByText('yopiq')).not.toBeNull();
  });

  it('stays open and shows the failure when the backend refuses', async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn<() => Promise<ConfirmFailure | void>>().mockResolvedValue({
      ok: false,
      message: 'Qabul qiluvchilar roʻyxati boʻsh.',
    });
    renderWithRouter(<SendFlow onConfirm={onConfirm} />);

    await user.click(screen.getByRole('button', { name: 'Hisobotni yuborish' }));

    expect((await screen.findByRole('alert')).textContent).toContain('Qabul qiluvchilar roʻyxati boʻsh.');
    expect(screen.queryByRole('alertdialog')).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Hisobotni yuborish' }).hasAttribute('aria-busy')).toBe(false);
  });

  it('treats a rejected request as "nothing changed" and lets the person try again or leave', async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn<() => Promise<ConfirmFailure | void>>().mockRejectedValueOnce(new Error('network'));
    renderWithRouter(<SendFlow onConfirm={onConfirm} />);

    await user.click(screen.getByRole('button', { name: 'Hisobotni yuborish' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Amal bajarilmadi. Hech narsa oʻzgarmadi.');

    await user.click(screen.getByRole('button', { name: 'Ortga' }));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});
