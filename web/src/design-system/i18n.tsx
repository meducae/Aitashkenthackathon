/**
 * Static Uzbek Latin strings for the design-system components. It stands in for next-intl, which the source project
 * used: components keep calling `useTranslations(namespace)` and `t(key, values)`, but no provider is needed and the
 * catalog is fixed (this site is Uzbek Latin only).
 *
 *   const t = useTranslations('ds.stepper');
 *   t('label');                               // "Qadamlar"
 *   t('position', { position: 2, total: 4 }); // "2-qadam, 4 tadan"
 *
 * Messages support `{name}` placeholders only. The catalog uses no ICU plural or select forms, and
 * testing/i18n.test.ts fails if one is added, so the formatter is extended before such a message ships. Values are
 * inserted as given: format numbers and dates before passing them.
 *
 * An unknown key or a missing placeholder value throws under test (vitest runs in mode "test"), so a broken string
 * fails the test instead of rendering. Elsewhere the full key path is shown in place of an unknown message (a missing
 * value leaves its `{name}`), with a console error in development.
 */

interface Catalog {
  readonly [key: string]: string | Catalog;
}

/** UZEX-final's messages/uz/ds.json without its showcase section. Uzbek Latin writes oʻ/gʻ with ʻ and the tutuq belgisi with ʼ. */
export const messages = {
  ds: {
    required: 'majburiy',
    loading: 'Yuklanmoqda…',
    pending: 'Bajarilmoqda…',
    close: 'Yopish',
    cancel: 'Bekor qilish',
    copy: 'Nusxa olish',
    copied: 'Nusxa olindi',
    copyFailed: 'Nusxa olib boʻlmadi. Matnni qoʻlda belgilang.',
    externalLink: 'yangi oynada ochiladi',
    numberField: {
      increment: 'Oshirish',
      decrement: 'Kamaytirish',
    },
    select: {
      placeholder: 'Tanlang',
    },
    comboBox: {
      showOptions: 'Variantlarni koʻrsatish',
      noResults: 'Hech narsa topilmadi',
    },
    notice: {
      info: 'Maʼlumot',
      success: 'Bajarildi',
      warning: 'Diqqat',
      critical: 'Xato',
    },
    confirm: {
      irreversible: 'Bu amalni ortga qaytarib boʻlmaydi.',
      failed: 'Amal bajarilmadi. Hech narsa oʻzgarmadi.',
    },
    drawer: {
      close: 'Panelni yopish',
    },
    table: {
      empty: 'Maʼlumot yoʻq.',
    },
    stepper: {
      label: 'Qadamlar',
      position: '{position}-qadam, {total} tadan',
      complete: 'bajarildi',
      current: 'joriy qadam',
      upcoming: 'hali boshlanmagan',
    },
    timeline: {
      done: 'Bajarildi',
      current: 'Hozir',
      pending: 'Kutilmoqda',
      blocked: 'Toʻxtab qolgan',
      skipped: 'Oʻtkazib yuborildi',
    },
    toast: {
      dismiss: 'Bildirishnomani yopish',
    },
    pagination: {
      label: 'Sahifalar',
      previous: 'Oldingi',
      next: 'Keyingi',
    },
    breadcrumbs: {
      label: 'Siz turgan joy',
    },
    descriptionList: {
      change: 'Oʻzgartirish',
      notProvided: 'Koʻrsatilmagan',
    },
    errorState: {
      title: 'Nimadir notoʻgʻri ketdi',
      description: 'Qayta urinib koʻring. Maʼlumotlaringiz oʻzgarmadi.',
      retry: 'Qayta urinish',
      traceId: 'Murojaat kodi',
      copyTraceId: 'Murojaat kodidan nusxa olish',
      support: 'Murojaat qilish',
    },
    permissionDenied: {
      title: 'Bu sahifa uchun ruxsatingiz yoʻq',
      requiredRole: 'Kerakli rol: {role}',
      grantedBy: 'Ruxsatni {grantor} beradi.',
      home: 'Bosh sahifaga qaytish',
    },
    notFound: {
      title: 'Topilmadi',
      description: 'Bu yozuv yoʻq yoki sizga koʻrinmaydi.',
    },
  },
} as const satisfies Catalog;

export type TranslationValues = Readonly<Record<string, string | number>>;

/** `t(key, values)`: the message at `namespace.key`, with its `{name}` placeholders filled from `values`. */
export type Translate = (key: string, values?: TranslationValues) => string;

const PLACEHOLDER = /\{([A-Za-z_]\w*)\}/g;

function lookup(path: string): string | undefined {
  let node: string | Catalog = messages;
  for (const part of path.split('.')) {
    if (typeof node === 'string' || !Object.hasOwn(node, part)) return undefined;
    node = node[part];
  }
  return typeof node === 'string' ? node : undefined;
}

/** Fails the test under vitest; elsewhere the caller shows a fallback, logged in development. */
function report(problem: string): void {
  if (import.meta.env.MODE === 'test') throw new Error(problem);
  if (import.meta.env.DEV) console.error(problem);
}

function format(path: string, message: string, values: TranslationValues | undefined): string {
  return message.replace(PLACEHOLDER, (placeholder, name: string) => {
    const value = values?.[name];
    if (value === undefined) {
      report(`[i18n] "${path}" needs a value for {${name}}.`);
      return placeholder;
    }
    return String(value);
  });
}

const translators = new Map<string, Translate>();

/**
 * The translator for a namespace ("ds", "ds.pagination"); keys may continue the path ("confirm.failed"). Named like
 * next-intl's hook so the components read the same, but it holds no state and needs no provider. The returned
 * function is the same object on every call for a namespace, so it is safe in effect dependencies.
 */
export function useTranslations(namespace: string): Translate {
  let translate = translators.get(namespace);
  if (!translate) {
    translate = (key, values) => {
      const path = namespace ? `${namespace}.${key}` : key;
      const message = lookup(path);
      if (message === undefined) {
        report(`[i18n] Unknown message key "${path}".`);
        return path;
      }
      return format(path, message, values);
    };
    translators.set(namespace, translate);
  }
  return translate;
}
