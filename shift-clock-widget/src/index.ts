import type { BlockFactory, BlockDefinition, ExternalBlockDefinition, BaseBlock } from "widget-sdk";
import { configurationSchema, uiSchema } from "./configuration-schema";
import { mountShiftClock } from "./shift-clock";
import type { ClockOptions, RefreshScope } from "./types";
import pkg from "../package.json";

/** Attributes handled by the widget; keep in step with configuration-schema.ts. All lowercase on purpose. */
const widgetAttributes: string[] = ["backendurl", "refresh", "refreshdelay", "demomode", "userid", "brand"];

interface Attrs {
  backendurl?: string;
  refresh?: string;
  refreshdelay?: string | number;
  demomode?: boolean | string;
  userid?: string;
  brand?: string;
}

/**
 * <shift-clock-widget backendurl="https://..." refresh="page"></shift-clock-widget>
 *
 * The factory receives the host's base class and the widget API. Unlike an iframe embed, the widget lives in the
 * Staffbase page itself, so it knows who is signed in and can reload the page after a group change.
 */
const factory: BlockFactory = (BaseBlockClass, widgetApi) => {
  return class ShiftClockBlock extends BaseBlockClass implements BaseBlock {
    private _mount: { destroy(): void } | null = null;

    public constructor() {
      super();
    }

    private get options(): ClockOptions {
      const a = this.parseAttributes<Attrs>();
      const refresh: RefreshScope = a.refresh === "app" || a.refresh === "none" ? a.refresh : "page";
      const delay = a.refreshdelay === undefined || a.refreshdelay === "" ? 600 : Number(a.refreshdelay);
      return {
        backendUrl: (a.backendurl || "").trim(),
        demo: a.demomode === true || a.demomode === "true",
        userId: (a.userid || "").trim() || undefined,
        refresh,
        refreshDelay: Number.isFinite(delay) ? Math.max(0, Math.min(5000, delay)) : 600,
        locale: this.contentLanguage,
        brand: (a.brand || "").replace(/^#/, ""),
      };
    }

    public renderBlock(container: HTMLElement): void {
      this._mount?.destroy();
      this._mount = mountShiftClock(container, this.options, { widgetApi });
    }

    /** The editor only needs a preview; it must not clock anyone in. */
    public renderBlockInEditor(container: HTMLElement): void {
      container.innerHTML =
        '<div style="font:14px/1.4 -apple-system,Segoe UI,Roboto,sans-serif;padding:16px;border:1px dashed #9ca3af;border-radius:12px;color:#374151">' +
        "<strong>Shift clock</strong><br>Clock in joins a group, clock out leaves it, then the page refreshes. Shown live to readers." +
        "</div>";
    }

    public unmountBlock(): void {
      this._mount?.destroy();
      this._mount = null;
    }

    public static get observedAttributes(): string[] {
      return widgetAttributes;
    }

    public attributeChangedCallback(...args: [string, string | undefined, string | undefined]): void {
      super.attributeChangedCallback.apply(this, args);
    }
  };
};

const blockDefinition: BlockDefinition = {
  name: "shift-clock-widget",
  factory,
  attributes: widgetAttributes,
  blockLevel: "block",
  configurationSchema,
  uiSchema,
  label: "Shift Clock (group-linked)",
};

const externalBlockDefinition: ExternalBlockDefinition = {
  blockDefinition,
  author: pkg.author,
  version: pkg.version,
};

/** Mandatory: registers the block with the hosting application. */
window.defineBlock(externalBlockDefinition);
