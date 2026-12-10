declare module "jest-axe" {
  export function axe(
    html: Element | string
  ): Promise<{ violations: Array<{ id: string; description: string }> }>;
  export const toHaveNoViolations: Record<
    string,
    (received: unknown) => {
      pass: boolean;
      message: () => string;
    }
  >;
}
