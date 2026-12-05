// Shared chat configuration for all pages.
// Modes: "chatling", "gemini", or "beta"
window.COMMON_TABLE_CHAT_MODE = "chatling";

// Chatling embed configuration.
// Replace chatbotId with your real Chatling bot id.
window.COMMON_TABLE_CHATLING = {
	chatbotId: "7843314965",
	scriptSrc: "https://chatling.ai/js/embed.js"
};

// Existing Gemini backend configuration (used when mode is "gemini").
window.COMMON_TABLE_CHAT_ENDPOINT = "https://ais-pre-uanud6caph7jycyiiesi43-413938524988.asia-southeast1.run.app/api/chat";

// Optional live-model settings sent with each request.
window.COMMON_TABLE_CHAT_SETTINGS = {
	persona: "michelin",
	dietaryPreference: "none",
	difficulty: "intermediate",
	temperature: 0.7
};

// Email sign-up box (shown on recipe pages and the Meal Planner).
// It stays hidden until formAction is filled in. Paste ONE of these:
//   Mailchimp:  Audience > Signup forms > Embedded forms, then copy the
//               form's action address (it contains "list-manage.com").
//   Buttondown: https://buttondown.com/api/emails/embed-subscribe/YOUR_USERNAME
window.COMMON_TABLE_NEWSLETTER = {
	formAction: "https://buttondown.com/api/emails/embed-subscribe/commontableadmin",
	heading: "Get a free weekly meal plan",
	blurb: "High-protein dinners under $5 a serve, with a shopping list, in your inbox every week. No spam, unsubscribe any time."
};
