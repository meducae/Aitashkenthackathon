import { DialogFrame, type DialogFrameProps } from '../Dialog/DialogFrame';

export type DrawerProps = Omit<DialogFrameProps, 'placement' | 'role'>;

/**
 * Side sheet for secondary detail (filters, an event's evidence, a record preview) without leaving the page.
 * A bottom sheet under 768 px. Same focus behaviour as Dialog.
 */
export function Drawer(props: DrawerProps) {
  return <DialogFrame {...props} placement="side" />;
}
