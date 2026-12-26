import { z } from "zod";

export const localAppUrl = z
  .string()
  .regex(
    /^http:\/\/cp-pair-[a-f0-9]{16}-(main|develop)-[a-f0-9]{10}\.localhost:[1-9][0-9]{3,4}$/,
  )
  .refine((url) => Number(url.split(":").at(-1)) <= 65535);
export const localBranch = z.enum(["main", "develop"]);
export const commitSha = z.string().regex(/^[a-f0-9]{40}$/);
