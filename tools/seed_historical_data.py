#!/usr/bin/env python3
"""
팀 6 하이브리드 자동복구 플랫폼 협업 허브(Redis) 최종 시딩 스크립트.
prgrmany/team6-hybrid-autorecovery-platform 실제 Git 커밋(11/08~12/02) 기준 #goals(5) · #dispatch(46) · #inbox(14) 동기화.
"""

import os
import json

GOALS = [
    {
        "id": 1,
        "title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "area": "inst-cp1/k8s",
        "owner": "이근규",
        "status": "done",
        "status_label": "달성완료",
        "target_date": "2026-11-27",
        "note": "11/8 민원 앱·전사 라벨·플레이북 / 11/9~10 깃허브 공유·IAM 배포(PR#1) / 11/12~13 KT 인프라(PR#4~7) / 11/17 KT-온프렘 연계(PR#12) / 11/20 DR 콘솔·측정 시작(PR#21·23·27) / 11/24~27 앱 보완·KPI 60s 측정 완료(PR#30·50~56)",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "updated_by": "이근규",
        "access_key": "LK85PRGR",
        "created_at": 1794099600,
        "updated_at": 1795770000
    },
    {
        "id": 3,
        "title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "area": "openstack/core",
        "owner": "정다운",
        "status": "done",
        "status_label": "달성완료",
        "target_date": "2026-12-01",
        "note": "11/9~13 OpenStack·KT Edge 연동 / 11/17~20 OVN 3망·DB 분리·k3s 구성(PR#11·15·20) / 11/21~25 노드 최적화·KT 워커 조인(9.9ms)·자동복구 / 11/26~12/1 DB 역할 전환·통합 관제 포털·연결구성도·시연 완성(PR#63·65)",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "updated_by": "정다운",
        "access_key": "RBPBW7L9",
        "created_at": 1794186000,
        "updated_at": 1796116800
    },
    {
        "id": 2,
        "title": "[Edge / DR] KT Edge·WAF, DR 트래픽 자동 전환 및 DB 복제·S3 백업 구축",
        "area": "inst-db01/mysql",
        "owner": "최진태",
        "status": "done",
        "status_label": "달성완료",
        "target_date": "2026-12-01",
        "note": "11/9~17 Edge·WAF 구축(PR#8) / 11/18~19 DR 트래픽 전환 자동화 / 11/19~25 DB 복제 및 S3 백업 구축(PR#32) / 11/26~12/1 통합 테스트 및 최종 검증 (RPO=0, RTO<60s)",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-4/a1",
        "updated_by": "최진태",
        "access_key": "JT77EDGE",
        "created_at": 1794187800,
        "updated_at": 1796113800
    },
    {
        "id": 4,
        "title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "area": "general",
        "owner": "정혜빈",
        "status": "done",
        "status_label": "달성완료",
        "target_date": "2026-11-27",
        "note": "11/9~13 CI/CD 사전 테스트 / 11/16~21 CI(GitHub Actions)·Argo CD 구축(PR#13·17·18·22) / 11/25 온프렘·DR 동시 배포 완성(PR#45·46) / 11/26~27 CI/CD 시연 영상 제작(PR#57~62)",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "updated_by": "정혜빈",
        "access_key": "HB94BINI",
        "created_at": 1794189600,
        "updated_at": 1795768800
    },
    {
        "id": 5,
        "title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "area": "inst-awsdr/dr",
        "owner": "백승호",
        "status": "done",
        "status_label": "달성완료",
        "target_date": "2026-12-01",
        "note": "11/9~13 AWS 테라폼 코드 작성 / 11/14~19 연결 확인·지표수집(PR#24) / 11/21~25 오케스트레이터·대시보드·시나리오 준비(PR#25·29·33·35) / 11/26~12/1 SLI·통합 테스트·최종 검증(PR#55·64)",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "updated_by": "백승호",
        "access_key": "BS0038SK",
        "created_at": 1794191400,
        "updated_at": 1796115000
    }
]
GOAL_ORDER = [1, 3, 2, 4, 5]
SHARES = [
    {
        "id": 42,
        "ts": 1796172234,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[12/02 Infra / Network] feat(dashboard): 하이브리드 관제 대시보드·통합 터미널 포털(dashboard/) 추가",
        "summary": "• (09:43 · 68f5aef) feat(dashboard): 하이브리드 관제 대시보드·통합 터미널 포털(dashboard/) 추가 | 변경 파일(173): dashboard/.github/workflows/deploy-pages.yml, dashboard/.gitignore, dashboard/README.md, dashboard/backend/portal_config.example.json, dashboard/backend/server.base.py, dashboard/backend/server.full.py 외 167개",
        "check_request": "Git 커밋(68f5aef..68f5aef) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:68f5aef",
            "1 commits",
            "dashboard/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1796172234,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 41,
        "ts": 1796171086,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[12/02 Runtime] Feat/error rate sli (#64)",
        "summary": "• (09:24 · ba7a413) Feat/error rate sli (#64) | 변경 파일(6): observability/README.md, observability/grafana/dashboards/ctl-ops-report.json, observability/grafana/dashboards/recovery-kpi.json, observability/grafana/incidents.yml, orchestrator/app/main.py, orchestrator/app/metrics.py",
        "check_request": "Git 커밋(ba7a413..ba7a413) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:ba7a413",
            "1 commits",
            "observability/",
            "orchestrator/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1796171086,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 46,
        "ts": 1796103960,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[12/01 전 파트 통합] OpenStack 2분 시연 음성 · 게스트 공유 링크(?g=) 및 최종 통합 검증 (PR #2)",
        "summary": "• (dashboard 3f5a104·1863488·ab3aeb4) 하이브리드 4터미널 시나리오, OpenStack 2분 시연 자막·음성 동기화, 암호화 게스트 링크(?g=) 구현 및 전 파트 최종 통합 검증 완료",
        "check_request": "최종 발표 및 제출 패키지 확정",
        "cfg_url": "https://figteam.ktci5.kr/?guest=doc",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "web",
        "crosscheck_hints": [
            "dashboard:3f5a104",
            "os_demo",
            "guest-link"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1796113800000-1",
                "author": "최진태",
                "content": "[Edge / DR 11/26~12/1] KT Edge 절체·DB 체인 복제·S3 백업 통합 테스트 및 최종 검증 완료했습니다.",
                "ts": 1796113800,
                "source": "web",
                "discord_message_id": ""
            },
            {
                "id": "srep-1796115000000-2",
                "author": "백승호",
                "content": "[Runtime 11/26~12/1] 관제 대시보드 및 장애 복구 시나리오 통합 테스트·최종 검증 완료했습니다.",
                "ts": 1796115000,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1796103960,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 40,
        "ts": 1796005162,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/30 Infra / Network] fix(dr): failback_db.yml 을 pod Primary 구조로 재작성 + 리허설 키트 [skip ci] 외 4건",
        "summary": "• (09:51 · 1a91276) fix(deploy): onprem-sample 에 pod MySQL(minwon-mysql) 복원 — 1단계 / • (09:54 · 00f397e) feat(deploy): pod MySQL 을 온프렘 쓰기 Primary 로 전환 — 2단계(컷오버) / • (09:57 · 441f086) docs(db): 온프렘 DB 역할 전환(pod Primary → db-01 복제·백업 → AWS dr) 설계·설정 반영 [skip ci] / • (10:35 · 92348d6) fix(dr): failback_db.yml 을 pod Primary 구조로 재작성 + 리허설 키트 [skip ci] / • (11:19 · 1efb132) revert: failback_db.yml 재작성(92348d6)을 main 에서 되돌림 — 담당자 리뷰 PR 로 이동 [skip ci] | 변경 파일(24): deploy/overlays/onprem-sample/kustomization.yaml, deploy/overlays/onprem-sample/mysql.yaml, deploy/overlays/onprem-sample/app.yaml, README.md, apps/minwon-app/README.md, deploy/overlays/onprem-sample/README.md 외 18개",
        "check_request": "Git 커밋(1a91276..1efb132) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:1efb132",
            "5 commits",
            "deploy/",
            "README.md/",
            "apps/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1796005162,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 45,
        "ts": 1795919280,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/29 Infra / Network] FIGTEAM 통합 운영 매뉴얼 및 협업 워크플로우 배포",
        "summary": "• (dashboard) 통합 운영 매뉴얼(/manual/), 협업 그레이존 해결 워크플로우(/workflow/) 및 C1~C6 계약 시각화 배포 완료",
        "check_request": "",
        "cfg_url": "https://figteam.ktci5.kr/manual/#overview",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "web",
        "crosscheck_hints": [
            "dashboard",
            "/manual/",
            "/workflow/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795919280,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 44,
        "ts": 1795852800,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/28 Infra / Network] DR 모의 4분할 통합 워룸 · compute4 메모리 완화(98%→63%) 완료",
        "summary": "• (dashboard) 4분할 xterm 통합 터미널 워룸, AI 협업 허브(Discord 웹로그인), compute4 메모리 최적화(98%→63%) 및 실시간 텔레메트리 연동 완료",
        "check_request": "최종 발표 시연 런북 리허설 점검",
        "cfg_url": "https://figteam.ktci5.kr/term/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "web",
        "crosscheck_hints": [
            "dashboard",
            "4분할 워룸",
            "compute4 63%"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795854000000-1",
                "author": "이근규",
                "content": "워룸 동시 연결 및 RTO 실측 42초 내외로 안정적입니다.",
                "ts": 1795854000,
                "source": "discord",
                "discord_message_id": ""
            },
            {
                "id": "srep-1795854600000-2",
                "author": "백승호",
                "content": "관제 지표 그래프도 실시간으로 정상 반영됩니다.",
                "ts": 1795854600,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795852800,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 39,
        "ts": 1795787874,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/27 Delivery] Revert \"demo: 제목 옆에 분홍 배지 추가 (시연용)\" 외 4건",
        "summary": "• (00:15 · 46906ef) Revert \"demo: 제목에 배포 테스트 v2 배지 추가\" / • (22:20 · d1c682d) chore(demo): 제목에 분홍 배지 추가 (시연용) / • (22:30 · 95bef76) Revert \"chore(demo): 제목에 분홍 배지 추가 (시연용)\" / • (22:48 · 999c8c1) demo: 제목 옆에 분홍 배지 추가 (시연용) / • (22:57 · 23d038d) Revert \"demo: 제목 옆에 분홍 배지 추가 (시연용)\" | 변경 파일(1): apps/minwon-app/templates/index.html",
        "check_request": "Git 커밋(46906ef..23d038d) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:23d038d",
            "5 commits",
            "apps/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795787874,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 38,
        "ts": 1795704983,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/26 Delivery] demo: 제목에 배포 테스트 v2 배지 추가",
        "summary": "• (23:56 · f3105fb) demo: 제목에 배포 테스트 v2 배지 추가 | 변경 파일(1): apps/minwon-app/templates/index.html",
        "check_request": "Git 커밋(f3105fb..f3105fb) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:f3105fb",
            "1 commits",
            "apps/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795704983,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 36,
        "ts": 1795679693,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/26 PM / Recovery] fix(deploy,chaos): HPA 메모리 흔들림 방지를 위한 리소스 상향 및 democonsole 치환 보완 외 5건",
        "summary": "• (10:34 · 46a8a9c) feat(chaos): 시연 콘솔 KPI 기준(60s) 정비 및 오케스트레이터 검증 연동 (v0.5) / • (12:10 · 83afe47) fix(recovery): L2 복구 시 Ready 파드 가드 조건 추가 및 불필요한 재기동 방지 / • (12:42 · fc3e8d4) feat(chaos): L1-1/2/3 K8s·ArgoCD 자가치유 완료 자동 추적 및 타임라인 요약 반영 / • (14:10 · b0836d7) feat(l2): ArgoCD ON 유지 상태에서 런타임 Unready 장애 주입 및 L2 복구 구현 / • (14:15 · 67f4fe3) fix(chaos): L2 런타임 장애 주입 명령 따옴표 이스케이프 문법 오류 수정 / 외 1건 커밋 반영 | 변경 파일(4): chaos/demo_console.py, infra/ansible/playbooks/recovery/l2_recover.yml, apps/minwon-app/main.py, deploy/overlays/onprem-sample/app.yaml",
        "check_request": "Git 커밋(46a8a9c..2e10b7a) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:2e10b7a",
            "6 commits",
            "chaos/",
            "infra/",
            "apps/"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795680600000-1",
                "author": "정다운",
                "content": "democonsole v0.5 UI 및 데스크탑 고정 뷰 동기화 커밋(fc85637·7b137ed) 반영 완료했습니다.",
                "ts": 1795680600,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795679693,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 37,
        "ts": 1795676046,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/26 Infra / Network] fix(chaos): democonsole 모바일 뷰 제거 및 강제 데스크탑 뷰(min-width: 1260px) 고정 외 2건",
        "summary": "• (15:13 · 7254968) feat(demo,minwon): democonsole v0.3 및 minwon 24시 센터 최신 구성·배포 사양 동기화 / • (15:40 · fc85637) feat(chaos): 재해복구 통합 시연 콘솔 v0.5 UI 및 시연 결과 요약 모달 동기화 / • (15:54 · 7b137ed) fix(chaos): democonsole 모바일 뷰 제거 및 강제 데스크탑 뷰(min-width: 1260px) 고정 | 변경 파일(18): README.md, apps/minwon-app/README.md, chaos/README.md, chaos/demo_console.py, chaos/democonsole.html, deploy/overlays/onprem-sample/app.yaml 외 12개",
        "check_request": "Git 커밋(7254968..7b137ed) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:7b137ed",
            "3 commits",
            "README.md/",
            "apps/",
            "chaos/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795676046,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 35,
        "ts": 1795671701,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/26 Runtime] Feat/monitoring live (#55)",
        "summary": "• (14:41 · 2a53dbf) Feat/monitoring live (#55) | 변경 파일(19): infra/ansible/inventory/recovery.ini, infra/ansible/roles/monitoring_stack/tasks/main.yml, infra/terraform/envs/aws-ctl/main.tf, infra/terraform/envs/aws-ctl/variables.tf, observability/README.md, observability/docker-compose.yml 외 13개",
        "check_request": "Git 커밋(2a53dbf..2a53dbf) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:2a53dbf",
            "1 commits",
            "infra/",
            "observability/",
            "orchestrator/"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795673400000-1",
                "author": "정다운",
                "content": "관제/운영 대시보드 분할 및 SLI 지표 포털 연동 확인했습니다.",
                "ts": 1795673400,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795671701,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 34,
        "ts": 1795618677,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/25 Delivery] ci: 이미지 빌드 후 온프렘·DR 배포 파일 sha 자동 갱신 외 4건",
        "summary": "• (11:33 · bef7430) ci: 이미지 빌드 후 온프렘·DR 배포 파일 sha 자동 갱신 / • (15:37 · 862d6e5) test: CD 데모용 빈 줄 추가 / • (23:24 · 37837ee) demo: 제목에 배포 테스트 v2 배지 추가 / • (23:45 · 6eb0211) Revert \"chore(deploy): 이미지 태그를 sha-9677247로 갱신 [skip ci]\" / • (23:57 · da239d4) Revert \"demo: 제목에 배포 테스트 v2 배지 추가\" | 변경 파일(5): .github/workflows/minwon-app-image.yml, apps/minwon-app/templates/index.html, deploy/overlays/dr/deployment.yaml, deploy/overlays/dr/kustomization.yaml, deploy/overlays/onprem-sample/app.yaml",
        "check_request": "Git 커밋(bef7430..da239d4) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:da239d4",
            "5 commits",
            ".github/",
            "apps/",
            "deploy/"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795590000000-1",
                "author": "이근규",
                "content": "Argo CD에서 sha 태그 감지 후 온프렘·AWS DR 동시 RollingUpdate 정상 동작 확인했습니다.",
                "ts": 1795590000,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795618677,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 33,
        "ts": 1795532236,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/24 Delivery] AWS DR minwon-app overlay 추가 (sha-9c814ac, ghcr-pull) 외 4건",
        "summary": "• (14:17 · f3b0b8f) wg_nodes.yml kt-hub allowed_ips를 서버 값(4개 대역)에 맞춤 / • (16:38 · e8e1b26) onprem-sample을 클러스터 현재 상태에 맞춤 (DB_HOST 10.10.2.10, NodePort 30080) / • (16:42 · 2ac1a26) onprem-sample 이미지를 sha-9c814ac로 변경 / • (16:45 · b3ed05a) 이미지 태그를 현재 sample과 같은 sha-300f62b로 변경 / • (23:57 · 7bb4768) AWS DR minwon-app overlay 추가 (sha-9c814ac, ghcr-pull) | 변경 파일(5): infra/ansible/inventory/group_vars/wg_nodes.yml, deploy/overlays/onprem-sample/app.yaml, deploy/overlays/dr/deployment.yaml, deploy/overlays/dr/kustomization.yaml, deploy/overlays/dr/service.yaml",
        "check_request": "Git 커밋(f3b0b8f..7bb4768) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:7bb4768",
            "5 commits",
            "infra/",
            "deploy/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795532236,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 31,
        "ts": 1795522207,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/24 PM / Recovery] feat(chaos): trigger orchestrator DB failback from L3-3 button 외 4건",
        "summary": "• (13:25 · b36c6b4) fix(chaos): block 10.200.0.2 ICMP in L3 fault injection and enable onprem L1/L2 SSH defaults / • (14:20 · 781e871) fix(recovery): use minwon-dr namespace and add /usr/local/bin to PATH in promote_db.yml / • (20:23 · abdbcba) fix(recovery): sync AWS DR complaints to on-prem DB and re-attach replica on failback / • (20:36 · 969a84d) fix(recovery): sync AWS DR DB on failback, re-attach replica, and auto-clear L3 chaos iptables / • (21:10 · 7be10fc) feat(chaos): trigger orchestrator DB failback from L3-3 button | 변경 파일(6): chaos/demo_console.py, infra/ansible/playbooks/recovery/promote_db.yml, infra/ansible/inventory/recovery.ini, infra/ansible/playbooks/recovery/failback_db.yml, orchestrator/runbooks.yml, infra/ansible/playbooks/recovery/switch_edge.yml",
        "check_request": "Git 커밋(b36c6b4..7be10fc) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:7be10fc",
            "5 commits",
            "chaos/",
            "infra/",
            "orchestrator/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795522207,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 32,
        "ts": 1795521037,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/24 Infra / Network] feat(k8s): 온프렘 kube-state-metrics 매니페스트 추가 (NodePort 30091, L1 관제용) 외 2건",
        "summary": "• (19:25 · cf50dac) fix(db): setup-replication-dr.sh 포트 사전점검 및 NAT 복제권한 추가 / • (19:36 · 5731529) feat(dr): AWS MySQL 승격 스크립트 잠금해제, 앱 동기화 도구 및 Failover/Failback 가이드 추가 / • (20:50 · 5d6c5c7) feat(k8s): 온프렘 kube-state-metrics 매니페스트 추가 (NodePort 30091, L1 관제용) | 변경 파일(5): scripts/db/setup-replication-dr.sh, docs/dr-failover-and-failback-guide.md, scripts/dr/aws/promote-mysql.sh, scripts/dr/aws/sync-sample-app.sh, deploy/system/kube-state-metrics/kube-state-metrics.yaml",
        "check_request": "Git 커밋(cf50dac..5d6c5c7) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:5d6c5c7",
            "3 commits",
            "scripts/",
            "docs/",
            "deploy/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795521037,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 30,
        "ts": 1795497556,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/24 Runtime] dr 지표수집, 엔서블 수정 외 2건",
        "summary": "• (11:04 · d82cddd) l2 실전모드, l3실전모드, 디코 문구 수정 / • (11:05 · 4b98921) Feat/monitoring live (#35) / • (14:19 · b85e818) dr 지표수집, 엔서블 수정 | 변경 파일(14): infra/ansible/inventory/recovery.ini, observability/alertmanager/alertmanager.yml, observability/blackbox/blackbox.yml, observability/docker-compose.yml, observability/prometheus/prometheus.yml, observability/prometheus/rules/alert-rules.yml 외 8개",
        "check_request": "Git 커밋(d82cddd..b85e818) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:b85e818",
            "3 commits",
            "infra/",
            "observability/",
            "orchestrator/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795497556,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 28,
        "ts": 1795430135,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/23 PM / Recovery] fix(recovery): restore min replicas and auto-detect k3s kubectl in l2_recover.yml",
        "summary": "• (19:35 · 4581207) fix(recovery): restore min replicas and auto-detect k3s kubectl in l2_recover.yml | 변경 파일(1): infra/ansible/playbooks/recovery/l2_recover.yml",
        "check_request": "Git 커밋(4581207..4581207) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:4581207",
            "1 commits",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795430135,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 27,
        "ts": 1795419287,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/23 Runtime] Feat/monitoring live (#33)",
        "summary": "• (16:34 · ab3894a) Feat/monitoring live (#33) | 변경 파일(7): .gitignore, infra/ansible/inventory/aws.ini, infra/ansible/playbooks/ctl_monitoring.yml, infra/ansible/playbooks/vars/ctl_wireguard.yml, infra/ansible/roles/wireguard/tasks/main.yml, infra/ansible/roles/wireguard/templates/wg0.conf.j2 외 1개",
        "check_request": "Git 커밋(ab3894a..ab3894a) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:ab3894a",
            "1 commits",
            ".gitignore/",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795419287,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 29,
        "ts": 1795391899,
        "area": "inst-db01/mysql",
        "status": "done",
        "status_label": "완료",
        "title": "[11/23 Edge / DR] feat: add DR backup recovery scripts and handoff docs",
        "summary": "• (08:58 · ca55ef2) feat: add DR backup recovery scripts and handoff docs | 변경 파일(27): scripts/dr/README.md, scripts/dr/aws/audit-current-replica.sh, scripts/dr/aws/check-fencing.sh, scripts/dr/aws/check-gtid.sh, scripts/dr/aws/check-replica.sh, scripts/dr/aws/failback-precheck.sh 외 21개",
        "check_request": "Git 커밋(ca55ef2..ca55ef2) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-4/a1",
        "goal_id": 2,
        "goal_title": "[Edge / DR] KT Edge·WAF, DR 트래픽 자동 전환 및 DB 복제·S3 백업 구축",
        "author": "최진태",
        "access_key": "JT77EDGE",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:ca55ef2",
            "1 commits",
            "scripts/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795391899,
        "handled_by": "최진태 (JT77EDGE)"
    },
    {
        "id": 26,
        "ts": 1795332544,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/22 PM / Recovery] fix(chaos): fix site/pod regex parsing while preserving CLI options and summary 외 2건",
        "summary": "• (15:07 · d7c7d7b) feat(chaos): add unified L1/L2/L3 demo console with 3-pane live terminals (v0.3) / • (16:22 · 571f59b) feat(app): add complaint input form and live DB complaints table view (v1.1.0) / • (16:29 · 4b3b696) fix(chaos): fix site/pod regex parsing while preserving CLI options and summary | 변경 파일(4): chaos/demo_console.py, apps/minwon-app/main.py, apps/minwon-app/templates/index.html, chaos/measure_rto.py",
        "check_request": "Git 커밋(d7c7d7b..4b3b696) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:4b3b696",
            "3 commits",
            "chaos/",
            "apps/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795332544,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 25,
        "ts": 1795330254,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/22 Runtime] 디코 알림 수정, 복구 kpi 대시보드 (#29)",
        "summary": "• (15:50 · c11f473) 디코 알림 수정, 복구 kpi 대시보드 (#29) | 변경 파일(4): observability/alertmanager/alertmanager.yml, observability/grafana/dashboards/recovery-kpi.json, observability/prometheus/rules/alert-rules.yml, orchestrator/app/engine.py",
        "check_request": "Git 커밋(c11f473..c11f473) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:c11f473",
            "1 commits",
            "observability/",
            "orchestrator/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795330254,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 24,
        "ts": 1795252487,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/21 PM / Recovery] feat(chaos): add one-click DR demo console app v0.1",
        "summary": "• (18:14 · 416676d) feat(chaos): add one-click DR demo console app v0.1 | 변경 파일(1): chaos/demo_console.py",
        "check_request": "Git 커밋(416676d..416676d) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:416676d",
            "1 commits",
            "chaos/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795252487,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 20,
        "ts": 1795164406,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/20 Runtime] Feat/orchestrator (#25) 외 3건",
        "summary": "• (12:08 · 1a85dd1) loki 경고 고르 제거 / • (12:39 · 11b77e0) blackbox user-agent 이름을 cloudfalare 규칙에 맞게 수정 / • (12:45 · 4ee223f) 재업로드 / • (17:46 · 8812291) Feat/orchestrator (#25) | 변경 파일(19): observability/alloy/config.alloy, observability/blackbox/blackbox.yml, infra/ansible/roles/monitoring_stack/defaults/main.yml, infra/ansible/roles/monitoring_stack/tasks/main.yml, observability/alertmanager/alertmanager.yml, observability/docker-compose.yml 외 13개",
        "check_request": "Git 커밋(1a85dd1..8812291) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:8812291",
            "4 commits",
            "observability/",
            "infra/",
            "orchestrator/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795164406,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 21,
        "ts": 1795155567,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/20 PM / Recovery] feat(recovery): L3 Failback DB 역동기화 및 승격 플레이북(failback_db.yml) 추가 외 1건",
        "summary": "• (12:42 · 7db1047) feat(chaos): L3 장애 주입, 원복 스크립트 및 RTO 측정 도구 추가 / • (15:19 · 4583188) feat(recovery): L3 Failback DB 역동기화 및 승격 플레이북(failback_db.yml) 추가 | 변경 파일(7): chaos/README.md, chaos/inject_l3_fault.sh, chaos/measure_rto.py, chaos/reports/.gitkeep, chaos/restore_l3_fault.sh, infra/ansible/playbooks/recovery/README.md 외 1개",
        "check_request": "Git 커밋(7db1047..4583188) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:4583188",
            "2 commits",
            "chaos/",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795155567,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 23,
        "ts": 1795152266,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/20 Delivery] 이미지 빌드에 APP_VERSION 주입 및 Trivy 스캔(경고만) 추가 외 1건",
        "summary": "• (14:09 · 69ac3d4) 하드코딩 시크릿 제거, 버전·파드 이름 환경변수화, Dockerfile 정리 / • (14:24 · dfb203e) 이미지 빌드에 APP_VERSION 주입 및 Trivy 스캔(경고만) 추가 | 변경 파일(4): apps/minwon-app/.dockerignore, apps/minwon-app/Dockerfile, apps/minwon-app/main.py, .github/workflows/minwon-app-image.yml",
        "check_request": "Git 커밋(69ac3d4..dfb203e) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:dfb203e",
            "2 commits",
            "apps/",
            ".github/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795152266,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 22,
        "ts": 1795143749,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/20 Infra / Network] feat(onprem): 온프렘 오픈스택 인프라·DB 원본 구축 스크립트 및 사이트 연계 규격",
        "summary": "• (12:02 · 6d71cfb) feat(onprem): 온프렘 오픈스택 인프라·DB 원본 구축 스크립트 및 사이트 연계 규격 | 변경 파일(16): README.md, infra/CLOUDS.md, infra/ansible/inventory/onprem.yml, infra/ansible/playbooks/onprem/baseline.yml, infra/openstack/add-compute/node-fix-clone.sh, infra/openstack/add-compute/peer-rules.sh 외 10개",
        "check_request": "Git 커밋(6d71cfb..6d71cfb) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:6d71cfb",
            "1 commits",
            "README.md/",
            "infra/",
            "scripts/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795143749,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 17,
        "ts": 1795074302,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/19 Runtime] loki , alloy 수집 외 3건",
        "summary": "• (15:10 · 6cf5213) 관제 ec2 테라폼, 프로메테우스,그라파나 스택 / • (15:31 · 73d0423) black box 체크 / • (16:28 · 2e75606) altermanager, 디코 알림 / • (16:45 · af12b1d) loki , alloy 수집 | 변경 파일(20): infra/ansible/playbooks/ctl_monitoring.yml, infra/ansible/roles/monitoring_stack/defaults/main.yml, infra/ansible/roles/monitoring_stack/tasks/main.yml, infra/ansible/roles/monitoring_stack/templates/env.j2, infra/terraform/envs/aws-ctl/.terraform.lock.hcl, infra/terraform/envs/aws-ctl/main.tf 외 14개",
        "check_request": "Git 커밋(6cf5213..af12b1d) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:af12b1d",
            "4 commits",
            "infra/",
            "observability/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795074302,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 43,
        "ts": 1795073400,
        "area": "inst-db01/mysql",
        "status": "done",
        "status_label": "완료",
        "title": "[11/18~19 Edge / DR] KT Edge ↔ AWS DR 트래픽 전환 자동화 검증 완료",
        "summary": "• KT Edge(14.63.212.190) Nginx upstream(10.10.1.100 ↔ 10.200.0.4:30080) switch_edge.yml 동적 절체 자동화 검증 완료",
        "check_request": "온프렘↔AWS DB 복제 및 S3 백업 단계 연계",
        "cfg_url": "https://figteam.ktci5.kr/network/?path=failover",
        "goal_id": 2,
        "goal_title": "[Edge / DR] KT Edge·WAF, DR 트래픽 자동 전환 및 DB 복제·S3 백업 구축",
        "author": "최진태",
        "access_key": "JT77EDGE",
        "source": "web",
        "crosscheck_hints": [
            "Edge/DR",
            "switch_edge.yml",
            "WG 10.200.0.4"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795073400,
        "handled_by": "최진태 (JT77EDGE)"
    },
    {
        "id": 19,
        "ts": 1795069481,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/19 Delivery] fig-dr nginx 리버스 프록시(80→30080) role 추가 외 2건",
        "summary": "• (09:50 · 6c0c623) WireGuard 외부 peer(KT 허브) 등록 / • (15:13 · aa86add) fig-dr SG에 80/443 인바운드 추가 / • (15:24 · 03b2c08) fig-dr nginx 리버스 프록시(80→30080) role 추가 | 변경 파일(6): infra/ansible/inventory/group_vars/wg_nodes.yml, infra/ansible/roles/wireguard/templates/wg0.conf.j2, infra/terraform/envs/aws/security.tf, infra/ansible/playbooks/aws-dr-proxy.yml, infra/ansible/roles/nginx_proxy/handlers/main.yml, infra/ansible/roles/nginx_proxy/tasks/main.yml",
        "check_request": "Git 커밋(6c0c623..03b2c08) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:03b2c08",
            "3 commits",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795069481,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 18,
        "ts": 1795068287,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/19 PM / Recovery] fix(recovery): 통합 인벤토리 추가 및 k3s DR/실환경 기준 복구 플레이북 보완",
        "summary": "• (15:04 · 5f54d1a) fix(recovery): 통합 인벤토리 추가 및 k3s DR/실환경 기준 복구 플레이북 보완 | 변경 파일(5): infra/ansible/inventory/recovery.ini, infra/ansible/playbooks/recovery/README.md, infra/ansible/playbooks/recovery/l2_recover.yml, infra/ansible/playbooks/recovery/promote_db.yml, infra/ansible/playbooks/recovery/switch_edge.yml",
        "check_request": "Git 커밋(5f54d1a..5f54d1a) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:5f54d1a",
            "1 commits",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795068287,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 15,
        "ts": 1795011485,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/18 Infra / Network] feat(deploy): 민원 앱 샘플 세트(onprem-sample) + GHCR 이미지 빌드 CI 외 1건",
        "summary": "• (17:01 · ea2a039) fix(cloudflare): update KT Cloud Edge IP to 14.63.212.190 / • (23:18 · 2f7e7b1) feat(deploy): 민원 앱 샘플 세트(onprem-sample) + GHCR 이미지 빌드 CI | 변경 파일(9): cloudflare/worker.js, infra/terraform/modules/cloudflare/main.tf, .github/workflows/minwon-app-image.yml, deploy/argocd/application-minwon-sample.yaml, deploy/overlays/onprem-sample/README.md, deploy/overlays/onprem-sample/app.yaml 외 3개",
        "check_request": "Git 커밋(ea2a039..2f7e7b1) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:2f7e7b1",
            "2 commits",
            "cloudflare/",
            "infra/",
            ".github/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795011485,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 16,
        "ts": 1795010218,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/18 Delivery] Rocky 8 WireGuard 모듈을 ELRepo kmod-wireguard로 설치 외 3건",
        "summary": "• (21:37 · 82ee6db) 관제(ctl)/DR(dr) VPC 분리 및 노드 간 SG를 EIP 기준으로 변경 / • (21:43 · b3cbc11) WG 커널 모듈 설치 추가, VPC 분리 반영 / • (22:31 · 43ea118) EC2를 x86(t3.small)로 변경 - arm Rocky 8엔 WireGuard 커널 모듈 없음 / • (22:56 · 0ab7085) Rocky 8 WireGuard 모듈을 ELRepo kmod-wireguard로 설치 | 변경 파일(6): infra/terraform/envs/aws/ec2.tf, infra/terraform/envs/aws/network.tf, infra/terraform/envs/aws/security.tf, infra/terraform/envs/aws/variables.tf, infra/ansible/inventory/aws.ini, infra/ansible/roles/wireguard/tasks/main.yml",
        "check_request": "Git 커밋(82ee6db..0ab7085) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:0ab7085",
            "4 commits",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795010218,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 14,
        "ts": 1794999593,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/18 PM / Recovery] fix(배포): 온프렘 Argo CD 저장소 주소(prgrmany), Probe(/healthz), Ingress 및 SITE 환경변수 수정",
        "summary": "• (19:59 · 4085dcf) fix(배포): 온프렘 Argo CD 저장소 주소(prgrmany), Probe(/healthz), Ingress 및 SITE 환경변수 수정 | 변경 파일(3): deploy/argocd/application-minwon.yaml, deploy/overlays/onprem/deployment.yaml, deploy/overlays/onprem/ingress.yaml",
        "check_request": "Git 커밋(4085dcf..4085dcf) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:4085dcf",
            "1 commits",
            "deploy/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794999593,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 13,
        "ts": 1794986354,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/18 Runtime] 인수인계",
        "summary": "• (16:19 · c34a95d) 인수인계 | 변경 파일(1): infra/terraform/envs/aws/ec2.tf",
        "check_request": "Git 커밋(c34a95d..c34a95d) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:c34a95d",
            "1 commits",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794986354,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 11,
        "ts": 1794905654,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/17 Infra / Network] fix(deploy): C1 표준 라벨(site=onprem, service=minwon-app) 준수 적용 외 3건",
        "summary": "• (16:24 · 300bdc5) docs: 2026-11-17 KT Edge WAF ↔ 온프레미스 연동 인터페이스 기준 README 상단 반영 / • (16:34 · 6efeb49) Revert \"docs: 2026-11-17 KT Edge WAF ↔ 온프레미스 연동 인터페이스 기준 README 상단 반영\" / • (17:52 · 6785ae8) feat(infra): 온프레미스·KT Edge·Cloudflare 터널 및 관제·배포 설정 현행화 / • (17:54 · d72d575) fix(deploy): C1 표준 라벨(site=onprem, service=minwon-app) 준수 적용 | 변경 파일(23): README.md, .gitignore, cloudflare/cloudflared/config.yml, cloudflare/cloudflared/k8s-tunnel.yaml, cloudflare/status-page/index.html, cloudflare/worker.js 외 17개",
        "check_request": "Git 커밋(300bdc5..d72d575) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:d72d575",
            "4 commits",
            "README.md/",
            ".gitignore/",
            "cloudflare/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794905654,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 10,
        "ts": 1794903671,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/17 Runtime] route 53은 콘솔로 전환, 태라폼에서 제거 외 1건",
        "summary": "• (16:16 · e36909a) route53 도메인 작성 필요, AWS SG에 ctl-dr 간 SSH 규칙 추가 / • (17:21 · a4c0d8d) route 53은 콘솔로 전환, 태라폼에서 제거 | 변경 파일(5): infra/terraform/envs/aws/security.tf, infra/terraform/envs/aws/outputs.tf, infra/terraform/envs/aws/route53.tf, infra/terraform/envs/aws/terraform.tfvars.example, infra/terraform/envs/aws/variables.tf",
        "check_request": "Git 커밋(e36909a..a4c0d8d) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:a4c0d8d",
            "2 commits",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794903671,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 12,
        "ts": 1794894249,
        "area": "inst-db01/mysql",
        "status": "done",
        "status_label": "완료",
        "title": "[11/17 Edge / DR] feat: add KT Cloud Edge WAF Ansible configuration",
        "summary": "• (14:44 · 4bb6c04) feat: add KT Cloud Edge WAF Ansible configuration | 변경 파일(7): kt-edge/ansible/playbooks/check-edge-waf.yml, kt-edge/ansible/playbooks/deploy-edge-nginx.yml, kt-edge/ansible/playbooks/deploy-waf.yml, kt-edge/ansible/roles/edge_waf/tasks/main.yml, kt-edge/ansible/roles/edge_waf/templates/edge-https.conf.j2, kt-edge/ansible/roles/edge_waf/templates/minwon.conf.j2 외 1개",
        "check_request": "Git 커밋(4bb6c04..4bb6c04) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-4/a1",
        "goal_id": 2,
        "goal_title": "[Edge / DR] KT Edge·WAF, DR 트래픽 자동 전환 및 DB 복제·S3 백업 구축",
        "author": "최진태",
        "access_key": "JT77EDGE",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:4bb6c04",
            "1 commits",
            "kt-edge/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794894249,
        "handled_by": "최진태 (JT77EDGE)"
    },
    {
        "id": 9,
        "ts": 1794718284,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/15 PM / Recovery] docs(계약): 4노드 WireGuard(10.200.0.1~4) 및 실제 구축 IP 대역·DR 위치(AWS) 반영 외 2건",
        "summary": "• (12:48 · a73a51b) feat(ktcloud): 4노드 메쉬(온프렘·AWS ctl·AWS dr) 대응 WireGuard Peer 확장 및 대역 반영 / • (13:11 · 403ce1c) feat(복구): L2·L3 자동복구 플레이북 3종 추가 및 DR 주소(10.200.0.4)·CODEOWNERS 반영 / • (13:51 · 8b1ed09) docs(계약): 4노드 WireGuard(10.200.0.1~4) 및 실제 구축 IP 대역·DR 위치(AWS) 반영 | 변경 파일(6): infra/ansible/roles/kt_wireguard_exporter/defaults/main.yml, infra/ansible/roles/kt_wireguard_exporter/templates/wg0.conf.j2, infra/ansible/playbooks/recovery/README.md, infra/ansible/playbooks/recovery/switch_edge.yml, contracts/C1-labels.yaml, contracts/ip-ports.yaml",
        "check_request": "Git 커밋(a73a51b..8b1ed09) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:8b1ed09",
            "3 commits",
            "infra/",
            "contracts/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794718284,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 8,
        "ts": 1794636522,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/14 PM / Recovery] feat(인프라): KT Cloud Edge-GW 프로비저닝 스크립트 및 WireGuard·Exporter Ansible 코드 추가 외 1건",
        "summary": "• (14:00 · dc6ec99) feat(recovery): add L2/L3 recovery playbooks and update CODEOWNERS / • (15:08 · 7c7e638) feat(인프라): KT Cloud Edge-GW 프로비저닝 스크립트 및 WireGuard·Exporter Ansible 코드 추가 | 변경 파일(20): .github/CODEOWNERS, infra/ansible/playbooks/recovery/README.md, infra/ansible/playbooks/recovery/l2_recover.yml, infra/ansible/playbooks/recovery/promote_db.yml, infra/ansible/playbooks/recovery/switch_edge.yml, .gitignore 외 14개",
        "check_request": "Git 커밋(dc6ec99..7c7e638) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:7c7e638",
            "2 commits",
            ".github/",
            "infra/",
            ".gitignore/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794636522,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 7,
        "ts": 1794472989,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/12 Delivery] feat(infra): AWS 노드 swap·WireGuard Ansible role 추가 외 1건",
        "summary": "• (16:51 · c697897) feat(infra): AWS Terraform S3 backend 및 provider 설정 / • (17:43 · 17f8399) feat(infra): AWS 노드 swap·WireGuard Ansible role 추가 | 변경 파일(11): .gitignore, infra/terraform/envs/aws/.terraform.lock.hcl, infra/terraform/envs/aws/versions.tf, infra/ansible/ansible.cfg, infra/ansible/inventory/aws.ini, infra/ansible/playbooks/aws-base.yml 외 5개",
        "check_request": "Git 커밋(c697897..17f8399) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:17f8399",
            "2 commits",
            ".gitignore/",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794472989,
        "handled_by": "정혜빈 (HB94BINI)"
    },
    {
        "id": 6,
        "ts": 1794471344,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/12 Runtime] aws_terraform_setting",
        "summary": "• (17:15 · fd73d9b) aws_terraform_setting | 변경 파일(8): infra/terraform/envs/aws/ec2.tf, infra/terraform/envs/aws/keypair.tf, infra/terraform/envs/aws/network.tf, infra/terraform/envs/aws/outputs.tf, infra/terraform/envs/aws/route53.tf, infra/terraform/envs/aws/security.tf 외 2개",
        "check_request": "Git 커밋(fd73d9b..fd73d9b) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:fd73d9b",
            "1 commits",
            "infra/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794471344,
        "handled_by": "백승호 (BS0038SK)"
    },
    {
        "id": 5,
        "ts": 1794385878,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/11 Infra / Network] Revert \"docs: 11/10 v2 아키텍처(관제 = kt cloud) 반영\"",
        "summary": "• (17:31 · cf595cf) Revert \"docs: 11/10 v2 아키텍처(관제 = kt cloud) 반영\" | 변경 파일(7): .github/CODEOWNERS, .gitignore, README.md, contracts/C1-labels.yaml, contracts/ip-ports.yaml, infra/README.md 외 1개",
        "check_request": "Git 커밋(cf595cf..cf595cf) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:cf595cf",
            "1 commits",
            ".github/",
            ".gitignore/",
            "README.md/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794385878,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 4,
        "ts": 1794291401,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/10 Infra / Network] docs: 11/09 담당 재배분 + v2 아키텍처(관제 = kt cloud) 반영",
        "summary": "• (15:16 · 824abee) docs: 11/09 담당 재배분 + v2 아키텍처(관제 = kt cloud) 반영 | 변경 파일(7): .github/CODEOWNERS, .gitignore, README.md, contracts/C1-labels.yaml, contracts/ip-ports.yaml, infra/README.md 외 1개",
        "check_request": "Git 커밋(824abee..824abee) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:824abee",
            "1 commits",
            ".github/",
            ".gitignore/",
            "README.md/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794291401,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 2,
        "ts": 1794204099,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/09 PM / Recovery] chore(git): .gitignore에 파이썬 캐시 파일 제외 추가",
        "summary": "• (15:01 · e3a69e4) chore(git): .gitignore에 파이썬 캐시 파일 제외 추가 | 변경 파일(1): .gitignore",
        "check_request": "Git 커밋(e3a69e4..e3a69e4) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:e3a69e4",
            "1 commits",
            ".gitignore/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794204099,
        "handled_by": "이근규 (LK85PRGR)"
    },
    {
        "id": 3,
        "ts": 1794202924,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/09 Infra / Network] feat(contracts): C1 라벨 v1.1 개정안 + CI 라벨 검사 + 폴더별 구조 설명",
        "summary": "• (14:42 · 9587abf) feat(contracts): C1 라벨 v1.1 개정안 + CI 라벨 검사 + 폴더별 구조 설명 | 변경 파일(18): .github/workflows/contracts-labels.yml, README.md, apps/README.md, chaos/README.md, contracts/C1-labels.yaml, contracts/README.md 외 12개",
        "check_request": "Git 커밋(9587abf..9587abf) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:9587abf",
            "1 commits",
            ".github/",
            "README.md/",
            "apps/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794202924,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 1,
        "ts": 1794124134,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/08 PM / Recovery] docs(계약): C1 라벨 표준에 harbor 및 k8s-node 서비스 추가 외 7건",
        "summary": "• (12:17 · d506fe8) Initial commit / • (12:43 · 97bb0e4) chore: initialize monorepo directory structure / • (12:52 · 9110cc5) feat(contracts): add CODEOWNERS and interface contracts (C1, C2) / • (13:08 · 439eca8) Update README.md / • (14:10 · d211bd3) feat(apps): complete minwon-app and Dockerfile (T1.1) / 외 3건 커밋 반영 | 변경 파일(26): README.md, .github/workflows/.gitkeep, apps/minwon-app/.gitkeep, chaos/.gitkeep, contracts/.gitkeep, deploy/helm/.gitkeep 외 20개",
        "check_request": "Git 커밋(d506fe8..72da741) 반영 및 연계 파트 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "git_sync",
        "crosscheck_hints": [
            "git:72da741",
            "8 commits",
            "README.md/",
            ".github/",
            "apps/"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1794124134,
        "handled_by": "이근규 (LK85PRGR)"
    }
]
INBOX_ITEMS = [
    {
        "id": 14,
        "ts": 1796172180,
        "updated_at": 1796173080,
        "discord_message_id": "dc-1796172180-14",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정다운",
        "raw_text": "#figteaminfra 기존 팀 파일 수정 0건으로 dashboard/ 통합(PR #65) 및 figteam.ktci5.kr(/network/, ?guest=doc) 최종 배포 완료했습니다.",
        "title": "[PR #65 머지] 팀 메인 저장소 dashboard/ 비중첩 통합 및 figteam.ktci5.kr 최종 배포 점검",
        "summary": "기존 팀 파일 수정 0건으로 dashboard/ 통합(PR #65) 및 figteam.ktci5.kr(/network/, ?guest=doc) 최종 배포 완료했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "openstack/core",
        "crosscheck_hints": [
            "PR #65",
            "68f5aef"
        ],
        "source": "git_sync",
        "linked_goal_id": 3,
        "handled_by": "정다운",
        "replies": [
            {
                "id": "drep-1796173080000-1",
                "author": "정다운",
                "content": "CI 무충돌 및 https://figteam.ktci5.kr HTTP 200 정상 확인 완료했습니다.",
                "ts": 1796173080,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 13,
        "ts": 1796005140,
        "updated_at": 1796006040,
        "discord_message_id": "dc-1796005140-13",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정다운",
        "raw_text": "#figteaminfra 11/30 pod Primary 컷오버(1a91276·00f397e) 이후 failback_db.yml 재작성본을 main에서 되돌리고(1efb132) 담당자 리뷰 PR #63으로 분리했습니다.",
        "title": "[PR #63 리뷰요청] 온프렘 DB 역할 전환(pod Primary→db-01 복제) 반영 failback_db.yml 담당자 검토",
        "summary": "11/30 pod Primary 컷오버(1a91276·00f397e) 이후 failback_db.yml 재작성본을 main에서 되돌리고(1efb132) 담당자 리뷰 PR #63으로 분리했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-db01/mysql",
        "crosscheck_hints": [
            "PR #63",
            "1efb132",
            "pod Primary"
        ],
        "source": "git_sync",
        "linked_goal_id": 3,
        "handled_by": "이근규",
        "replies": [
            {
                "id": "drep-1796006040000-1",
                "author": "이근규",
                "content": "리허설 키트(ok=29, failed=0, 체인 복제 Yes) 검증 근거 확인했습니다. 승인 후 aws-ctl 반영 진행합니다.",
                "ts": 1796006040,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 12,
        "ts": 1795832400,
        "updated_at": 1795833300,
        "discord_message_id": "dc-1795832400-12",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정다운",
        "raw_text": "#figteaminfra 메인 대시보드 1초 실시간 갱신 및 데스크탑 FHD 고정 뷰 적용 완료되었습니다. 각 노드 상태 확인 부탁드립니다.",
        "title": "메인 대시보드 FHD 고정 뷰 및 실시간 LIVE 관제 토글 검증",
        "summary": "메인 대시보드 1초 실시간 갱신 및 데스크탑 FHD 고정 뷰 적용 완료되었습니다. 각 노드 상태 확인 부탁드립니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "openstack/core",
        "crosscheck_hints": [
            "대시보드 FHD",
            "LIVE 1s"
        ],
        "source": "git_sync",
        "linked_goal_id": 3,
        "handled_by": "이근규",
        "replies": [
            {
                "id": "drep-1795833300000-1",
                "author": "이근규",
                "content": "대시보드 5대 인프라 카드 및 텔레메트리 1초 갱신 정상 작동 확인했습니다.",
                "ts": 1795833300,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 11,
        "ts": 1795765500,
        "updated_at": 1795766400,
        "discord_message_id": "dc-1795765500-11",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정혜빈",
        "raw_text": "#figteaminfra GitHub Actions - Argo CD 연동 배포 토큰 유효기간 정상이며, 온프렘·DR 동시 배포 시연 검증 완료했습니다.",
        "title": "GHCR 배포 토큰 및 Argo CD Webhook 점검 (시연 PR #57~#62)",
        "summary": "GitHub Actions - Argo CD 연동 배포 토큰 유효기간 정상이며, 온프렘·DR 동시 배포 시연 검증 완료했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "general",
        "crosscheck_hints": [
            "PR #57~#62",
            "GHCR"
        ],
        "source": "git_sync",
        "linked_goal_id": 4,
        "handled_by": "정혜빈",
        "replies": [
            {
                "id": "drep-1795766400000-1",
                "author": "정혜빈",
                "content": "CI/CD 시연 영상 및 원복 커밋(c5f2013) 정리 완료했습니다.",
                "ts": 1795766400,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 10,
        "ts": 1795669200,
        "updated_at": 1795670100,
        "discord_message_id": "dc-1795669200-10",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "이근규",
        "raw_text": "#figteaminfra PR #51·#56에서 Ready 파드 가드 조건과 HPA 메모리 흔들림 방지 리소스 상향을 적용했습니다. CoreDNS 지연 확인 부탁드립니다.",
        "title": "[fix/83afe47·2e10b7a] L2 복구 Ready 파드 가드, HPA 메모리 상향 및 CoreDNS 점검",
        "summary": "PR #51·#56에서 Ready 파드 가드 조건과 HPA 메모리 흔들림 방지 리소스 상향을 적용했습니다. CoreDNS 지연 확인 부탁드립니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-cp1/k8s",
        "crosscheck_hints": [
            "PR #51",
            "PR #56"
        ],
        "source": "git_sync",
        "linked_goal_id": 1,
        "handled_by": "백승호",
        "replies": [
            {
                "id": "drep-1795670100000-1",
                "author": "백승호",
                "content": "Prometheus coredns 지연 5ms 이하 및 HPA 안정화 확인 완료했습니다.",
                "ts": 1795670100,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 9,
        "ts": 1795569300,
        "updated_at": 1795570200,
        "discord_message_id": "dc-1795569300-9",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "최진태",
        "raw_text": "#figteaminfra db-01 인스턴스 3306 포트 온프렘 k8s 대역(172.20.0.0/24) 및 KT WG 대역 인바운드 허용 요청드립니다.",
        "title": "OpenStack db-01 VM 방화벽 3306 포트 개방 요청",
        "summary": "db-01 인스턴스 3306 포트 온프렘 k8s 대역(172.20.0.0/24) 및 KT WG 대역 인바운드 허용 요청드립니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-db01/mysql",
        "crosscheck_hints": [
            "sg-db",
            "포트 3306"
        ],
        "source": "git_sync",
        "linked_goal_id": 2,
        "handled_by": "정다운",
        "replies": [
            {
                "id": "drep-1795570200000-1",
                "author": "정다운",
                "content": "보안그룹 sg-db에 앱망·s1·AWS DR 3306 허용 규칙 반영 완료했습니다.",
                "ts": 1795570200,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 8,
        "ts": 1795522200,
        "updated_at": 1795523100,
        "discord_message_id": "dc-1795522200-8",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "이근규",
        "raw_text": "#figteaminfra PR #38·#42~#44에서 DR 네임스페이스 경로, failback 시 DR 민원 역동기화, L3 chaos iptables 자동 해제를 반영했습니다.",
        "title": "[fix/781e871·969a84d] promote_db minwon-dr 경로 및 failback_db DR 역동기화·iptables 자동정리",
        "summary": "PR #38·#42~#44에서 DR 네임스페이스 경로, failback 시 DR 민원 역동기화, L3 chaos iptables 자동 해제를 반영했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-db01/mysql",
        "crosscheck_hints": [
            "PR #38",
            "PR #43",
            "PR #44"
        ],
        "source": "git_sync",
        "linked_goal_id": 1,
        "handled_by": "최진태",
        "replies": [
            {
                "id": "drep-1795523100000-1",
                "author": "최진태",
                "content": "Failover → Failback 전 구간 무유실(RPO=0) 검증 완료했습니다.",
                "ts": 1795523100,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 7,
        "ts": 1795497000,
        "updated_at": 1795497900,
        "discord_message_id": "dc-1795497000-7",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정혜빈",
        "raw_text": "#figteaminfra PR #37·#39에서 wg_nodes.yml 허용 대역 4개를 서버 실값에 맞추고 DB_HOST/NodePort 30080을 동기화했습니다.",
        "title": "[fix/f3b0b8f·e8e1b26] WG kt-hub allowed_ips 4개 대역 일치 및 onprem-sample 실클러스터 동기화",
        "summary": "PR #37·#39에서 wg_nodes.yml 허용 대역 4개를 서버 실값에 맞추고 DB_HOST/NodePort 30080을 동기화했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-cp1/k8s",
        "crosscheck_hints": [
            "PR #37",
            "PR #39"
        ],
        "source": "git_sync",
        "linked_goal_id": 4,
        "handled_by": "이근규",
        "replies": [
            {
                "id": "drep-1795497900000-1",
                "author": "이근규",
                "content": "KT 허브 피어 라우팅 및 onprem-sample 배포 정상 확인했습니다.",
                "ts": 1795497900,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 6,
        "ts": 1795430100,
        "updated_at": 1795431000,
        "discord_message_id": "dc-1795430100-6",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "이근규",
        "raw_text": "#figteaminfra PR #34에서 L2 복구 시 최소 레플리카 복원 및 k3s kubectl 경로 자동 탐지를 반영했습니다.",
        "title": "[fix/4581207] L2 복구 플레이북(l2_recover.yml) min replicas 복원 및 k3s kubectl 자동탐지 보완",
        "summary": "PR #34에서 L2 복구 시 최소 레플리카 복원 및 k3s kubectl 경로 자동 탐지를 반영했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-cp1/k8s",
        "crosscheck_hints": [
            "PR #34",
            "4581207"
        ],
        "source": "git_sync",
        "linked_goal_id": 1,
        "handled_by": "정다운",
        "replies": [
            {
                "id": "drep-1795431000000-1",
                "author": "정다운",
                "content": "온프렘 k8s-cp1에서 l2_recover.yml 정상 실행 확인했습니다.",
                "ts": 1795431000,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 5,
        "ts": 1795332540,
        "updated_at": 1795333440,
        "discord_message_id": "dc-1795332540-5",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "이근규",
        "raw_text": "#figteaminfra PR #31에서 measure-rto 스크립트의 site/pod 정규식 파싱 결함을 수정하고 CLI 옵션 요약을 보존했습니다.",
        "title": "[fix/4b3b696] chaos RTO 측정 스크립트 site/pod 정규식 파싱 오류 수정",
        "summary": "PR #31에서 measure-rto 스크립트의 site/pod 정규식 파싱 결함을 수정하고 CLI 옵션 요약을 보존했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-cp1/k8s",
        "crosscheck_hints": [
            "PR #31",
            "4b3b696"
        ],
        "source": "git_sync",
        "linked_goal_id": 1,
        "handled_by": "백승호",
        "replies": [
            {
                "id": "drep-1795333440000-1",
                "author": "백승호",
                "content": "RTO 자동 측정 출력 및 KPI 대시보드 파싱 정상 확인했습니다.",
                "ts": 1795333440,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 4,
        "ts": 1795068240,
        "updated_at": 1795069140,
        "discord_message_id": "dc-1795068240-4",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "이근규",
        "raw_text": "#figteaminfra PR #16에서 통합 인벤토리와 k3s DR 실환경 경로 기준으로 복구 플레이북을 보완했습니다.",
        "title": "[fix/5f54d1a] 통합 인벤토리 및 k3s DR 실환경 기준 복구 플레이북 동기화 점검",
        "summary": "PR #16에서 통합 인벤토리와 k3s DR 실환경 경로 기준으로 복구 플레이북을 보완했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-db01/mysql",
        "crosscheck_hints": [
            "PR #16",
            "5f54d1a"
        ],
        "source": "git_sync",
        "linked_goal_id": 1,
        "handled_by": "최진태",
        "replies": [
            {
                "id": "drep-1795069140000-1",
                "author": "최진태",
                "content": "KT Edge 및 AWS DR 인벤토리 대상 호스트 일치 확인 완료했습니다.",
                "ts": 1795069140,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 3,
        "ts": 1795010160,
        "updated_at": 1795011060,
        "discord_message_id": "dc-1795010160-3",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정혜빈",
        "raw_text": "#figteaminfra ARM Rocky 8에서 WireGuard 커널 모듈이 없어 x86 t3.small 및 ELRepo kmod-wireguard로 전환했습니다.",
        "title": "[fix/43ea118·0ab7085] AWS DR Rocky 8 ARM WireGuard 커널 모듈 미지원 → x86(t3.small)+ELRepo 전환",
        "summary": "ARM Rocky 8에서 WireGuard 커널 모듈이 없어 x86 t3.small 및 ELRepo kmod-wireguard로 전환했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-awsdr/dr",
        "crosscheck_hints": [
            "43ea118",
            "0ab7085",
            "WG 모듈"
        ],
        "source": "git_sync",
        "linked_goal_id": 4,
        "handled_by": "백승호",
        "replies": [
            {
                "id": "drep-1795011060000-1",
                "author": "백승호",
                "content": "AWS DR wg0 10.200.0.4 핸드셰이크 정상 확인 완료했습니다.",
                "ts": 1795011060,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 2,
        "ts": 1794999540,
        "updated_at": 1795000440,
        "discord_message_id": "dc-1794999540-2",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "이근규",
        "raw_text": "#figteaminfra PR #12 기준으로 온프렘 Argo CD repoURL, readinessProbe(/healthz), SITE 환경변수를 실환경에 맞췄습니다.",
        "title": "[fix/4085dcf] 온프렘 Argo CD 저장소 주소(prgrmany), /healthz Probe 및 Ingress 동기화 요청",
        "summary": "PR #12 기준으로 온프렘 Argo CD repoURL, readinessProbe(/healthz), SITE 환경변수를 실환경에 맞췄습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-cp1/k8s",
        "crosscheck_hints": [
            "PR #12",
            "4085dcf"
        ],
        "source": "git_sync",
        "linked_goal_id": 1,
        "handled_by": "정다운",
        "replies": [
            {
                "id": "drep-1795000440000-1",
                "author": "정다운",
                "content": "k8s-cp1 Argo CD Sync 및 /healthz 200 OK 확인 완료했습니다.",
                "ts": 1795000440,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 1,
        "ts": 1794905640,
        "updated_at": 1794906540,
        "discord_message_id": "dc-1794905640-1",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정다운",
        "raw_text": "#figteaminfra C1 라벨 CI 검사 기준에 맞춰 deploy/overlays/onprem 매니페스트 라벨을 전수 보정 완료했습니다.",
        "title": "[fix/d72d575] 온프렘 배포 매니페스트 C1 표준 라벨(site=onprem, service=minwon-app) 위반 점검",
        "summary": "C1 라벨 CI 검사 기준에 맞춰 deploy/overlays/onprem 매니페스트 라벨을 전수 보정 완료했습니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "Git 이력·과제 연동",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-cp1/k8s",
        "crosscheck_hints": [
            "d72d575",
            "C1 라벨"
        ],
        "source": "git_sync",
        "linked_goal_id": 3,
        "handled_by": "이근규",
        "replies": [
            {
                "id": "drep-1794906540000-1",
                "author": "이근규",
                "content": "C1 라벨 검사 CI(contracts-labels.yml) 통과 확인 완료했습니다.",
                "ts": 1794906540,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    }
]


def seed(r, team_id: int = 1):
    goals_key = f"fw:goals:{team_id}"
    order_key = f"fw:goalorder:{team_id}"
    p = r.pipeline()
    for g in GOALS:
        p.hset(goals_key, str(g["id"]), json.dumps(g, ensure_ascii=False))
    p.delete(order_key)
    for gid in GOAL_ORDER:
        p.rpush(order_key, str(gid))
    p.set("fw:seq:goal", max(g["id"] for g in GOALS))
    p.execute()

    shares_sorted = sorted(SHARES, key=lambda s: s["ts"], reverse=True)
    shares_key = f"fw:shares:{team_id}"
    p = r.pipeline()
    p.delete(shares_key)
    for s in shares_sorted:
        p.rpush(shares_key, json.dumps(s, ensure_ascii=False))
    p.set("fw:seq:share", max(s["id"] for s in shares_sorted))
    p.execute()

    inbox_sorted = sorted(INBOX_ITEMS, key=lambda x: x["ts"], reverse=True)
    inbox_key = f"fw:discord:inbox:{team_id}"
    inbox_order_key = f"fw:discord:order:{team_id}"
    p = r.pipeline()
    p.delete(inbox_key)
    p.delete(inbox_order_key)
    for item in inbox_sorted:
        p.hset(inbox_key, str(item["id"]), json.dumps(item, ensure_ascii=False))
        p.rpush(inbox_order_key, str(item["id"]))
    p.set("fw:seq:discord_inbox", max(item["id"] for item in inbox_sorted))
    p.execute()
    print(f"[+] Seeded {len(GOALS)} goals, {len(shares_sorted)} shares, {len(inbox_sorted)} inbox items.")


if __name__ == "__main__":
    import redis
    redis_url = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
    redis_password = os.environ.get("REDIS_PASSWORD")
    if not redis_password and os.path.exists("/etc/figteam-wiki/env"):
        for line in open("/etc/figteam-wiki/env"):
            if line.startswith("REDIS_PASSWORD="):
                redis_password = line.split("=", 1)[1].strip().strip('"').strip("'")
    r = redis.Redis.from_url(redis_url, password=redis_password or None, decode_responses=True, socket_timeout=5)
    seed(r, team_id=1)
