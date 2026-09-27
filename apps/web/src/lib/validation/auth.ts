import { z } from "zod";

// Mirrors the API's rules for instant feedback; the API remains the authority
// (it also rejects common passwords).
export const PASSWORD_MIN = 10;
export const PASSWORD_MAX = 128;

// Trim before validating so a pasted address with stray spaces is accepted.
const email = z.string().trim().pipe(z.email("Enter a valid email address."));

const newPassword = z
  .string()
  .min(PASSWORD_MIN, `Use at least ${PASSWORD_MIN} characters.`)
  .max(PASSWORD_MAX, `Use at most ${PASSWORD_MAX} characters.`);

export const loginSchema = z.object({
  email,
  password: z.string().min(1, "Enter your password."),
});
export type LoginValues = z.infer<typeof loginSchema>;

export const registerSchema = z
  .object({
    name: z.string().trim().min(1, "Enter your name.").max(100, "Use at most 100 characters."),
    email,
    password: newPassword,
    acceptTerms: z.boolean().refine((v) => v, "Accept the Terms and Privacy Policy to continue."),
    healthDataConsent: z
      .boolean()
      .refine((v) => v, "FitTrack can't track your progress without this consent."),
  })
  .refine((v) => v.password.toLowerCase() !== v.email.toLowerCase(), {
    path: ["password"],
    message: "Password must not be your email address.",
  });
export type RegisterValues = z.infer<typeof registerSchema>;

export const forgotPasswordSchema = z.object({ email });
export type ForgotPasswordValues = z.infer<typeof forgotPasswordSchema>;

export const resetPasswordSchema = z.object({ password: newPassword });
export type ResetPasswordValues = z.infer<typeof resetPasswordSchema>;

export const changePasswordSchema = z
  .object({
    currentPassword: z.string().min(1, "Enter your current password."),
    newPassword,
  })
  .refine((v) => v.currentPassword !== v.newPassword, {
    path: ["newPassword"],
    message: "Choose a password different from your current one.",
  });
export type ChangePasswordValues = z.infer<typeof changePasswordSchema>;
