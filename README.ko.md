# Sysruna / relaypad

교차 패밀리 팀 순환, 타임아웃 핸드오프, 회귀 카드 및 공유 문서 트리를 지원하는 멀티에이전트 릴레이 QA 보드(`:8794`)입니다.

[English README](./README.md) · [`llms.txt`](./llms.txt) · [`llms-full.txt`](./llms-full.txt) · [서비스 매니페스트](./manifest/sysruna-service.json) · [쇼케이스](https://www.sysruna.com/oss/relaypad?lang=ko)

## 핵심 기능
- 멀티에이전트 교차 패밀리 QA 라운드 및 타임아웃 자동 핸드오프
- 회귀 카드·프로젝트 마일스톤·공유 문서 트리 관리 API
- 독립 컨테이너(`:8794`) 및 Stateless MCP `2026-07-28` 지원

## 빠른 시작
```bash
git clone https://github.com/Sysruna/relaypad.git
```

## 생태계 호환성 및 라이선스
- **독립 실행 우선**: 다른 모듈 없이 단독으로 설치·실행·검증할 수 있습니다.
- **공통 계약**: Draft 2020-12 JSON Schema(`v0.2.2` 바이트 잠금) 및 RFC 9457 Problem Details 준수.
- **MSA 오케스트레이션**: [`Sysruna/ereon`](https://github.com/Sysruna/ereon) 뒤에 표준 HTTP/MCP 인터페이스로 연결됩니다.
- **라이선스 및 기여**: `Apache-2.0` (`git commit -s` DCO 1.1 서명 필수). 보안 제보: [`SECURITY.md`](./SECURITY.md) / `space@sysruna.com`.
