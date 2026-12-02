const STATIC_AVATAR_SRC = '/e-cargo-graph-avatar.png?v=2'
const THINKING_AVATAR_SRC = '/network_loading_reversed_transparent.gif'

export function AssistantAvatar({ isThinking }: { isThinking: boolean }) {
  return (
    <div
      aria-label={isThinking ? 'E-CARGO Agent is preparing a response' : 'E-CARGO Agent'}
      className={isThinking ? 'assistant-avatar assistant-avatar-thinking' : 'assistant-avatar'}
      role="img"
    >
      {isThinking ? (
        <>
          <img
            alt=""
            aria-hidden="true"
            className="assistant-avatar-image assistant-avatar-thinking-static"
            src={STATIC_AVATAR_SRC}
          />
          <img
            alt=""
            aria-hidden="true"
            className="assistant-avatar-image assistant-avatar-thinking-image"
            src={THINKING_AVATAR_SRC}
          />
        </>
      ) : (
        <img alt="" aria-hidden="true" className="assistant-avatar-image" src={STATIC_AVATAR_SRC} />
      )}
    </div>
  )
}
