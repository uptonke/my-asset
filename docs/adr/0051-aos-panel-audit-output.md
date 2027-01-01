# Claude audit output allowance

Proposed against 9dcc5797. Supersedes only the Anthropic row of ADR 0045. A reported step 3 max_tokens finish leaves the paid panel incomplete. Reserve 1024 tokens with thinking off, 1664 on low, 1792 on medium and 1920 on high for each of steps 3 and 6. These include reasoning. The standard preset uses low. The incident's actual effort and required completion length are unknown.

Keep the other seats, six calls, consent digest and server budget policy unchanged. At the test rates the highest profile reserves 99968 microdollars. Real rates can disable a profile. Reject exhausted outputs and never retry automatically.

Publish the HQ modules and separately deploy JWT-verified aos-panel. Mismatched previews fail validation until both are current. Refresh and prepare again. Roll back both together. No SQL, credential, price or scheduler change.
