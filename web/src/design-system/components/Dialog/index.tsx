import { DialogFrame, type DialogFrameProps } from './DialogFrame';

export type DialogProps = Omit<DialogFrameProps, 'placement'>;

/**
 * Centered modal dialog. Focus moves into it on open and returns to the trigger on close; Tab cycles inside;
 * Esc closes unless `isLocked`. For irreversible or binding actions use ConfirmDialog.
 */
export function Dialog(props: DialogProps) {
  return <DialogFrame {...props} placement="center" />;
}
