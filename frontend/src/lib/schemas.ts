/**
 * Form rules (Zod). They mirror the backend rules so people see mistakes
 * instantly; the backend still checks everything again.
 */
import { z } from "zod";

export const registerSchema = z.object({
  full_name: z.string().trim().min(1, "Please enter your name").max(150),
  email: z.email("Please enter a valid email address"),
  password: z.string().min(10, "Use at least 10 characters"),
  accept_privacy: z.boolean().refine((v) => v, "Please read and accept the privacy notice"),
});
export type RegisterInput = z.infer<typeof registerSchema>;

export const loginSchema = z.object({
  email: z.email("Please enter a valid email address"),
  password: z.string().min(1, "Please enter your password"),
});
export type LoginInput = z.infer<typeof loginSchema>;

export const householdSchema = z.object({
  name: z.string().trim().min(1, "Please name your household").max(120),
  timezone: z.string().min(1),
  fy_start_month: z.number().int().min(1).max(12),
});
export type HouseholdInput = z.infer<typeof householdSchema>;
