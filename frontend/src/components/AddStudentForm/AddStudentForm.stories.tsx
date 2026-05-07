import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, waitFor, within } from '@storybook/test';
import AddStudentForm from './AddStudentForm';

const meta: Meta<typeof AddStudentForm> = {
  title: 'Forms/AddStudentForm',
  component: AddStudentForm,
  parameters: {
    layout: 'centered',
    docs: {
      description: {
        component:
          'Strict-validation add-student form. Phone-number country code drives `billing_tier` (domestic = +91, international = anything else). Server re-classifies on insert; client tier is UX only.',
      },
    },
  },
  args: {
    batchId: 1,
    onCreated: fn(),
    // Default mock: pretend the server accepts the payload.
    submit: fn().mockResolvedValue({ id: 1 }),
  },
  tags: ['autodocs'],
};
export default meta;

type Story = StoryObj<typeof AddStudentForm>;

/** Pristine — nothing entered. */
export const Empty: Story = {};

/** Submit with empty input — gateway must reject, no submit() call. */
export const ValidationError_Empty: Story = {
  play: async ({ canvasElement, args }) => {
    const c = within(canvasElement);
    await userEvent.click(c.getByRole('button', { name: /add student/i }));
    await waitFor(() => expect(c.getByRole('alert')).toBeVisible());
    expect(args.submit).not.toHaveBeenCalled();
  },
};

/** Number without "+" — gateway must reject. */
export const ValidationError_NoCountryCode: Story = {
  play: async ({ canvasElement, args }) => {
    const c = within(canvasElement);
    await userEvent.type(c.getByLabelText(/student name/i), 'Asha');
    await userEvent.type(c.getByLabelText(/^age$/i), '14');
    await userEvent.type(c.getByPlaceholderText(/whatsapp/i), '9876543210');
    await userEvent.click(c.getByRole('button', { name: /add student/i }));
    const err = await c.findByRole('alert');
    expect(err).toHaveTextContent(/country code/i);
    expect(args.submit).not.toHaveBeenCalled();
  },
};

/** Domestic happy path — tooltip stays hidden. */
export const Valid_Domestic: Story = {
  play: async ({ canvasElement }) => {
    const c = within(canvasElement);
    await userEvent.type(c.getByLabelText(/student name/i), 'Asha');
    await userEvent.type(c.getByLabelText(/^age$/i), '14');
    await userEvent.type(
      c.getByPlaceholderText(/whatsapp/i),
      '+919876543210',
    );

    const tip = c
      .getByText(/Global Delivery Rate/i)
      .closest('[role="status"]')!;
    expect(tip.getAttribute('data-visible')).toBe('false');
  },
};

/** International live-typing — tooltip reveals before submit. */
export const Valid_InternationalRevealsTooltip: Story = {
  play: async ({ canvasElement }) => {
    const c = within(canvasElement);
    await userEvent.type(
      c.getByPlaceholderText(/whatsapp/i),
      '+971501234567',
    );
    await waitFor(() => {
      const tip = c
        .getByText(/International number detected/i)
        .closest('[role="status"]')!;
      expect(tip.getAttribute('data-visible')).toBe('true');
    });
  },
};

/** Submit a valid +91 payload and verify billing_tier=domestic. */
export const SubmitsDomestic: Story = {
  args: {
    submit: fn().mockResolvedValue({ id: 42 }),
  },
  play: async ({ canvasElement, args }) => {
    const c = within(canvasElement);
    await userEvent.type(c.getByLabelText(/student name/i), 'Asha');
    await userEvent.type(c.getByLabelText(/^age$/i), '14');
    await userEvent.type(
      c.getByPlaceholderText(/whatsapp/i),
      '+919876543210',
    );
    await userEvent.click(c.getByRole('button', { name: /add student/i }));
    await waitFor(() =>
      expect(args.submit).toHaveBeenCalledWith(
        expect.objectContaining({ billing_tier: 'domestic' }),
      ),
    );
  },
};

/** Submit a valid +971 payload and verify billing_tier=international. */
export const SubmitsInternational: Story = {
  args: {
    submit: fn().mockResolvedValue({ id: 99 }),
  },
  play: async ({ canvasElement, args }) => {
    const c = within(canvasElement);
    await userEvent.type(c.getByLabelText(/student name/i), 'Asha');
    await userEvent.type(c.getByLabelText(/^age$/i), '14');
    await userEvent.type(
      c.getByPlaceholderText(/whatsapp/i),
      '+971501234567',
    );
    await userEvent.click(c.getByRole('button', { name: /add student/i }));
    await waitFor(() =>
      expect(args.submit).toHaveBeenCalledWith(
        expect.objectContaining({ billing_tier: 'international' }),
      ),
    );
  },
};

/** Server rejects — error surfaced, inputs preserved. */
export const ServerError: Story = {
  args: {
    submit: fn().mockRejectedValue(new Error('Batch not found')),
  },
  play: async ({ canvasElement }) => {
    const c = within(canvasElement);
    await userEvent.type(c.getByLabelText(/student name/i), 'Asha');
    await userEvent.type(c.getByLabelText(/^age$/i), '14');
    await userEvent.type(
      c.getByPlaceholderText(/whatsapp/i),
      '+919876543210',
    );
    await userEvent.click(c.getByRole('button', { name: /add student/i }));
    expect(await c.findByText(/Batch not found/)).toBeVisible();
    expect(c.getByLabelText(/student name/i)).toHaveValue('Asha');
  },
};
