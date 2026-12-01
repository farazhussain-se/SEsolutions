import type { UiSchema } from "@rjsf/utils";
import type { JSONSchema7 } from "json-schema";

/**
 * Attribute names are all-lowercase single words on purpose: the DOM lowercases attribute names, and
 * observedAttributes is matched against the literal string, so a camelCase name never sees updates from Studio.
 */
export const configurationSchema: JSONSchema7 = {
  properties: {
    backendurl: { type: "string", title: "Backend URL" },
    refresh: {
      type: "string",
      title: "Refresh after clock in / clock out",
      enum: ["page", "app", "none"],
      default: "page",
    },
    refreshdelay: { type: "number", title: "Delay before refreshing (ms)", default: 600 },
    demomode: { type: "boolean", title: "Demo mode", default: false },
    userid: { type: "string", title: "User ID override (testing only)" },
    brand: { type: "string", title: "Accent colour (6 hex digits, optional)" },
  },
};

export const uiSchema: UiSchema = {
  backendurl: {
    "ui:help":
      "HTTPS address of the shift clock backend (it holds the Staffbase token and does the group join/leave). Leave empty to use demo mode.",
  },
  refresh: {
    "ui:help":
      "After a verified clock in/out the widget reloads so content shown to the group appears or disappears. 'page' reloads this page, 'app' reloads the whole app (menus and spaces too), 'none' never reloads.",
  },
  refreshdelay: { "ui:help": "A short pause lets Staffbase apply the membership change before the page reloads." },
  demomode: { "ui:help": "Runs entirely in the browser with sample data. Nothing is sent anywhere, and the page is never reloaded." },
  userid: { "ui:help": "Normally empty: the signed-in Staffbase user is used. Set only to test as someone else." },
  brand: { "ui:help": "Defaults to the page's brand colour." },
};
