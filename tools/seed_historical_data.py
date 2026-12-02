#!/usr/bin/env python3
"""
팀 6 하이브리드 자동복구 플랫폼 협업 허브(Redis) 최종 시딩 스크립트.
prgrmany/team6-hybrid-autorecovery-platform Git 이력(PR #1~#65) 및 5대 파트 최종 일정(11/8~12/1) 기준 동기화.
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
        "id": 15,
        "ts": 1796116800,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/26~12/1] 전 파트 최종 통합 검증 · DB 역할 전환 · figteam 포털 완성 (PR #63·#64·#65)",
        "summary": "온프렘 DB 역할 전환(pod Primary → db-01 복제·S3 백업 → AWS DR 체인), compute4 메모리 완화(98%→63%), figteam 통합 포털·연결구성도(/network/)·OpenStack 2분 시연 워룸·문서 게스트 로그인 최종 반영 및 팀 저장소 통합(PR #65) 완료",
        "check_request": "최종 발표 및 제출 패키지 점검 완료",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "web",
        "crosscheck_hints": [
            "PR #63 failback",
            "PR #64 error-rate SLI",
            "PR #65 dashboard"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1796117100000-1",
                "author": "최진태",
                "content": "[Edge / DR 11/26~12/1] KT Edge 전환·DB 체인 복제·S3 백업 통합 테스트 및 최종 검증 완료했습니다.",
                "ts": 1796117100,
                "source": "web",
                "discord_message_id": ""
            },
            {
                "id": "srep-1796117400000-2",
                "author": "백승호",
                "content": "[Runtime 11/26~12/1] SLI 에러율 지표(PR #64) 및 L1/L2/L3 장애 복구 시나리오 통합 테스트·최종 검증 완료했습니다.",
                "ts": 1796117400,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1796117400,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 14,
        "ts": 1795919280,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "FIGTEAM 통합 운영 매뉴얼 및 협업 허브 고도화",
        "summary": "원인에 대한 문제 해결 고도화, 협업 그레이존 해결 워크플로우(/workflow/) 및 통합 매뉴얼(/manual/) 배포 완료",
        "check_request": "",
        "cfg_url": "https://figteam.ktci5.kr/manual/#overview",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "web_bridge",
        "crosscheck_hints": [
            "통합 운영 매뉴얼",
            "협업 워크플로우"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795919280,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 13,
        "ts": 1795852800,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "DR 모의 시나리오 4분할 통합 워룸 및 실시간 텔레메트리 연동 완료",
        "summary": "온프렘/오픈스택 장애 주입부터 AWS 절체까지 한눈에 관제 가능한 4분할 터미널 워룸 구축 및 RTO 자동 계측 연동 완료",
        "check_request": "최종 발표 시연 런북 리허설 점검 요청",
        "cfg_url": "https://figteam.ktci5.kr/term/",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "web",
        "crosscheck_hints": [
            "워룸 4분할 xterm",
            "RTO 60초 이내"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795854000000-1",
                "author": "이근규",
                "content": "워룸 동시 연결 및 RTO 실측 42초 내외로 아주 안정적입니다. 수고하셨습니다!",
                "ts": 1795854000,
                "source": "discord",
                "discord_message_id": ""
            },
            {
                "id": "srep-1795854600000-2",
                "author": "백승호",
                "content": "관제 지표 그래프도 실시간으로 잘 따라옵니다.",
                "ts": 1795854600,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795854600,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 12,
        "ts": 1795768800,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/26~27] CI/CD 온프렘·DR 동시 배포 시연 검증 및 영상 제작 완료 (PR #57~#62)",
        "summary": "PR 머지 → GitHub Actions 빌드 → GHCR sha 태그 갱신 → Argo CD 온프렘/DR 동시 배포 시연(PR #57~#62) 및 발표 영상 제작 완료",
        "check_request": "최종 발표 슬라이드 시연 영상 삽입 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "web",
        "crosscheck_hints": [
            "PR #57~#62",
            "CI/CD 시연 영상"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795768800,
        "handled_by": "정혜빈"
    },
    {
        "id": 11,
        "ts": 1795759800,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/26~27] 관제·운영 대시보드 분할, 이슈 자동 기록 및 SLI 지표 완성 (PR #55)",
        "summary": "관제용/운영용 Grafana 대시보드 분할, 오탐방지 시간 단축, 이슈 자동 기록 및 SLI 지표 반영(PR #55). C1 라벨 17건 전원 준수",
        "check_request": "포털 관제 지표 연동 확인 요청",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "web",
        "crosscheck_hints": [
            "PR #55",
            "SLI 지표",
            "NodePort 30091"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795761600000-1",
                "author": "정다운",
                "content": "포털 상단 텔레메트리 및 대시보드 연동 완료 확인했습니다.",
                "ts": 1795761600,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795761600,
        "handled_by": "백승호"
    },
    {
        "id": 10,
        "ts": 1795678200,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/24~27] 민원 앱 보완 · 시연 콘솔 v0.5 KPI(60s) · L1/L2 측정 파트 완료 (PR #30·#50~#56)",
        "summary": "민원 앱 DB 테이블 UI 보완(PR #30), L1-1/2/3 자가치유 자동 추적(PR #52), ArgoCD ON 런타임 Unready L2 복구(PR #51·#53), KPI 60s 기준 정비·HPA 리소스 상향(PR #50·#56)으로 측정 파트 완료",
        "check_request": "democonsole v0.5 UI 및 L1/L2/L3 측정 타임라인 확인",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "web",
        "crosscheck_hints": [
            "PR #50~#56",
            "KPI 60s",
            "L1/L2 자동 추적"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795680000000-1",
                "author": "정다운",
                "content": "democonsole v0.5 UI 동기화 및 데스크탑 뷰 고정 커밋(fc85637·7b137ed) 반영했습니다.",
                "ts": 1795680000,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795680000,
        "handled_by": "이근규"
    },
    {
        "id": 9,
        "ts": 1795599000,
        "area": "openstack/core",
        "status": "done",
        "status_label": "완료",
        "title": "[11/21~25] 노드 1:1 최적화 · KT 워커(node1) 조인(9.9ms) · 재부팅 자동복구 및 KSM 구축",
        "summary": "하이퍼바이저 compute 1·3·4 1:1 전담 배치, KT Cloud node1(10.200.0.5) 하이브리드 k3s 워커 조인 검증(9.9ms), s1 watchdog 30초 자동복구 및 온프렘 kube-state-metrics(30091)·AWS DR 승격 도구(5731529) 반영",
        "check_request": "재부팅 자동복구 및 3사 WG 라우팅 정상화 확인 완료",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a6",
        "goal_id": 3,
        "goal_title": "[Infra / Network] 온프렘 OpenStack·OVN 3망·통합 관제 포털 및 시연 완성",
        "author": "정다운",
        "access_key": "RBPBW7L9",
        "source": "web",
        "crosscheck_hints": [
            "KT 워커 9.9ms",
            "watchdog 30s",
            "KSM 30091"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795599900000-1",
                "author": "이근규",
                "content": "k8s-cp1 /healthz 정상 응답 및 failback DB 동기화(PR #42~#44)까지 연계 확인했습니다.",
                "ts": 1795599900,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795599900,
        "handled_by": "정다운 (RBPBW7L9)"
    },
    {
        "id": 8,
        "ts": 1795594200,
        "area": "inst-db01/mysql",
        "status": "done",
        "status_label": "완료",
        "title": "[11/19~25] 온프렘↔AWS DB GTID 복제 및 Amazon S3 백업 구축 완료 (PR #32)",
        "summary": "DR 백업·복구 스크립트 및 인수인계 문서 반영(PR #32), 온프렘 db-01 ↔ AWS DR MySQL 8.4 GTID 복제 및 정기 S3 Full/Binlog 백업 파이프라인 구축 완료",
        "check_request": "RPO=0 무유실 복제 및 S3 백업 적재 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/?path=replication",
        "goal_id": 2,
        "goal_title": "[Edge / DR] KT Edge·WAF, DR 트래픽 자동 전환 및 DB 복제·S3 백업 구축",
        "author": "최진태",
        "access_key": "JT77EDGE",
        "source": "web",
        "crosscheck_hints": [
            "PR #32",
            "GTID 복제",
            "S3 백업"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795594200,
        "handled_by": "최진태"
    },
    {
        "id": 7,
        "ts": 1795588800,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/25] GitHub Actions 이미지 빌드 및 온프렘·DR 동시 배포 완성 (PR #45·#46)",
        "summary": "AWS DR minwon-app overlay(PR #45) 및 이미지 빌드 후 온프렘·DR 배포 파일 sha 자동 갱신 워크플로우(PR #46) 머지로 온프렘·DR 동시 GitOps 배포 완성",
        "check_request": "k8s-cp1 및 AWS DR Argo CD 동시 Sync 확인 요청",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "web",
        "crosscheck_hints": [
            "PR #45 DR overlay",
            "PR #46 sha 자동 갱신"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795590000000-1",
                "author": "이근규",
                "content": "Argo CD에서 sha 태그 감지 후 온프렘·DR RollingUpdate 정상 동작 확인했습니다.",
                "ts": 1795590000,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795590000,
        "handled_by": "정혜빈"
    },
    {
        "id": 6,
        "ts": 1795504800,
        "area": "inst-awsdr/dr",
        "status": "done",
        "status_label": "완료",
        "title": "[11/21~25] Recovery Orchestrator · 복구 KPI 대시보드 및 L2/L3 시나리오 준비 (PR #25·#29·#33·#35)",
        "summary": "오케스트레이터 지표 수집(PR #25), Discord 알림·복구 KPI 대시보드(PR #29), L2/L3 실전모드 및 DR 지표수집·Ansible 연동(PR #33·#35) 완료",
        "check_request": "L2/L3 실전 장애 주입 시나리오 통합 테스트 진행",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
        "goal_id": 5,
        "goal_title": "[Runtime] AWS Terraform, 관제 지표 수집·KPI 대시보드 및 시나리오 검증",
        "author": "백승호",
        "access_key": "BS0038SK",
        "source": "web",
        "crosscheck_hints": [
            "PR #25·#29",
            "PR #33·#35",
            "L2/L3 실전모드"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795504800,
        "handled_by": "백승호"
    },
    {
        "id": 5,
        "ts": 1795249200,
        "area": "general",
        "status": "done",
        "status_label": "완료",
        "title": "[11/16~21] GitHub Actions CI(Trivy) · AWS DR 기반 및 Argo CD 구축 (PR #13·#17·#18·#22)",
        "summary": "AWS Terraform/Ansible 기반(PR #13·#14·#17·#18), 하드코딩 시크릿 제거·APP_VERSION 주입·Trivy 취약점 스캔 CI 및 Argo CD GitOps 구축(PR #22) 완료",
        "check_request": "온프렘·DR 동시 배포 오버레이 최종 연결 진행",
        "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
        "goal_id": 4,
        "goal_title": "[Delivery] GitHub Actions·Argo CD 온프렘/DR 동시 배포 및 시연 완성",
        "author": "정혜빈",
        "access_key": "HB94BINI",
        "source": "web",
        "crosscheck_hints": [
            "PR #22",
            "GitHub Actions",
            "Argo CD"
        ],
        "discord_sent": true,
        "replies": [],
        "updated_at": 1795249200,
        "handled_by": "정혜빈"
    },
    {
        "id": 4,
        "ts": 1795165200,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/20] 재해복구 콘솔(v0.1~v0.3) 개발, L3 장애 주입·RTO 측정 시작 (PR #21·#23·#27·#28)",
        "summary": "L3 장애 주입·원복·RTO 측정 도구(PR #21), Failback DB 역동기화 플레이북(PR #23), 원클릭 DR 시연 콘솔 v0.1~v0.3(PR #27·#28) 개발 착수 및 RTO 파싱 보완(PR #31)",
        "check_request": "온프렘 OVN 3망·k3s 및 AWS DR 연동 테스트",
        "cfg_url": "https://figteam.ktci5.kr/term/",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "web",
        "crosscheck_hints": [
            "PR #21 RTO 측정",
            "PR #23 failback_db",
            "PR #27·#28 democonsole"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795166100000-1",
                "author": "정다운",
                "content": "[Infra / Network 11/17~20] OpenStack OVN 3망 격리·db-01 분리·k3s 클러스터 및 온프렘 코어 구축(PR #15·#20) 완료해 연동 준비 마쳤습니다.",
                "ts": 1795166100,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795166100,
        "handled_by": "이근규"
    },
    {
        "id": 3,
        "ts": 1795077000,
        "area": "inst-db01/mysql",
        "status": "done",
        "status_label": "완료",
        "title": "[11/9~19] KT Edge·WAF 구축(PR #8), DR 트래픽 전환 자동화 및 관제 지표 개통",
        "summary": "KT Cloud Edge Nginx·ModSecurity WAF Ansible 구축(PR #8), 장애 시 AWS DR(10.200.0.4:30080) 트래픽 자동 전환(switch_edge.yml) 파이프라인 완성",
        "check_request": "DB 복제 및 S3 백업 파이프라인 단계 연계",
        "cfg_url": "https://figteam.ktci5.kr/network/?path=failover",
        "goal_id": 2,
        "goal_title": "[Edge / DR] KT Edge·WAF, DR 트래픽 자동 전환 및 DB 복제·S3 백업 구축",
        "author": "최진태",
        "access_key": "JT77EDGE",
        "source": "web",
        "crosscheck_hints": [
            "PR #8 KT Edge WAF",
            "switch_edge.yml"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1795079400000-1",
                "author": "백승호",
                "content": "[Runtime 11/14~19] AWS 관제 EC2·Prometheus·Grafana·Loki·Alloy·Alertmanager·Blackbox 연결 확인 및 지표 수집(PR #24) 개통했습니다.",
                "ts": 1795079400,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1795079400,
        "handled_by": "최진태"
    },
    {
        "id": 2,
        "ts": 1794902400,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/12~17] KT Cloud 인프라·4노드 WG 메쉬 구축 및 온프렘 연계 (PR #4~#7·#11·#12)",
        "summary": "KT Cloud Edge-GW 프로비저닝·WireGuard/Exporter(PR #4), 4노드 메시 Peer 확장(PR #5), L2/L3 복구 플레이북 3종(PR #6), 4노드 계약(PR #7) 및 온프렘 ArgoCD/Probe/Ingress 연계(PR #12·#16) 완료",
        "check_request": "KT Edge ↔ 온프렘 s1(10.200.0.2) 양방향 라우팅 확인",
        "cfg_url": "https://figteam.ktci5.kr/network/",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "web",
        "crosscheck_hints": [
            "PR #4~#7",
            "PR #11·#12",
            "WG 10.200.0.1~4"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1794904200000-1",
                "author": "정다운",
                "content": "[Infra / Network 11/9~13·11/17] OpenStack 멀티노드·KT Edge 발신 WireGuard 연동 및 Cloudflare 터널·C1 라벨 현행화(PR #11) 반영 완료했습니다.",
                "ts": 1794904200,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1794904200,
        "handled_by": "이근규"
    },
    {
        "id": 1,
        "ts": 1794299400,
        "area": "inst-cp1/k8s",
        "status": "done",
        "status_label": "완료",
        "title": "[11/8~10] 민원 앱 개발 · 전사 라벨 배포 · 플레이북 · 깃허브 공유 및 IAM 계정 배포 (PR #1)",
        "summary": "11/8 모노레포 초기화·민원 앱 개발(d211bd3)·전사 C1/C2 라벨 및 CODEOWNERS 배포(9110cc5·72da741)·복구 플레이북 초안 작성, 11/9~10 깃허브 저장소 공유·C1 라벨 CI 검사(PR #1) 및 클라우드 IAM 계정 배포 완료",
        "check_request": "각 파트 클라우드 계정 접속 및 C1 라벨 기준 개발 착수",
        "cfg_url": "https://figteam.ktci5.kr/workflow/",
        "goal_id": 1,
        "goal_title": "[PM / Recovery] 민원 앱·전사 라벨·KT 연계·재해복구 콘솔 및 RTO 측정 완성",
        "author": "이근규",
        "access_key": "LK85PRGR",
        "source": "web",
        "crosscheck_hints": [
            "d211bd3 minwon-app",
            "PR #1 C1 라벨 CI",
            "IAM 계정 배포"
        ],
        "discord_sent": true,
        "replies": [
            {
                "id": "srep-1794466800000-1",
                "author": "백승호",
                "content": "[Runtime 11/9~13] AWS 인프라 Terraform 코드 작성(fd73d9b) 진행·반영했습니다.",
                "ts": 1794466800,
                "source": "web",
                "discord_message_id": ""
            },
            {
                "id": "srep-1794550800000-2",
                "author": "정혜빈",
                "content": "[Delivery 11/9~13] AWS Terraform S3 backend(c697897) 및 CI/CD 파이프라인 사전 테스트 완료했습니다.",
                "ts": 1794550800,
                "source": "web",
                "discord_message_id": ""
            }
        ],
        "updated_at": 1794550800,
        "handled_by": "이근규"
    }
]
INBOX_ITEMS = [
    {
        "id": 4,
        "ts": 1795832400,
        "updated_at": 1796023862,
        "discord_message_id": "dc-1795833600-4",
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
        "classify_reason": "과제 키워드 감지",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "openstack/core",
        "crosscheck_hints": [
            "대시보드 FHD 고정",
            "LIVE 1s 토글"
        ],
        "source": "discord",
        "linked_goal_id": 3,
        "handled_by": "정다운 (RBPBW7L9)",
        "replies": [
            {
                "id": "drep-1795833300000-1",
                "author": "이근규",
                "content": "대시보드 5대 인프라 카드 및 텔레메트리 1초 갱신 정상 작동 확인했습니다.",
                "ts": 1795833300,
                "source": "discord",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 3,
        "ts": 1795765500,
        "updated_at": 1795765500,
        "discord_message_id": "dc-1795766700-3",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "정혜빈",
        "raw_text": "#figteaminfra GitHub Actions - ArgoCD 연동 배포 토큰 유효기간 정상이며, 시연용 컨테이너 빌드 대기 상태입니다.",
        "title": "GHCR 배포 토큰 및 Webhook URL 만료 점검 안내",
        "summary": "GitHub Actions - ArgoCD 연동 배포 토큰 유효기간 정상이며, 시연용 컨테이너 빌드 대기 상태입니다.",
        "category": "share",
        "category_label": "공유 정보",
        "task_status": "read",
        "task_status_label": "확인완료",
        "classify_reason": "정보 공유",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "general",
        "crosscheck_hints": [
            "GitHub Token",
            "ArgoCD Webhook"
        ],
        "source": "discord",
        "linked_goal_id": 4,
        "handled_by": "정혜빈",
        "replies": []
    },
    {
        "id": 2,
        "ts": 1795669200,
        "updated_at": 1795670700,
        "discord_message_id": "dc-1795670400-2",
        "reply_to_msg_id": "",
        "channel": "figteaminfra",
        "author": "이근규",
        "raw_text": "#figteaminfra k8s-cp1 및 w1 노드 자가치유 시 CoreDNS 부하 테스트 결과 이상 여부 점검 부탁드립니다.",
        "title": "온프렘 K3s CoreDNS 및 메트릭 서버 리스타트 점검",
        "summary": "k8s-cp1 및 w1 노드 자가치유 시 CoreDNS 부하 테스트 결과 이상 여부 점검 부탁드립니다.",
        "category": "task",
        "category_label": "처리할 과제",
        "task_status": "done",
        "task_status_label": "처리완료",
        "classify_reason": "과제 키워드 감지",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-cp1/k8s",
        "crosscheck_hints": [
            "CoreDNS 지연시간",
            "k3s pods"
        ],
        "source": "discord",
        "linked_goal_id": 1,
        "handled_by": "백승호",
        "replies": [
            {
                "id": "drep-1795670700000-1",
                "author": "백승호",
                "content": "Prometheus coredns_dns_request_duration_seconds 지표 정상 범위(5ms 이하) 확인 완료했습니다.",
                "ts": 1795670700,
                "source": "web",
                "discord_message_id": ""
            }
        ]
    },
    {
        "id": 1,
        "ts": 1795569300,
        "updated_at": 1795570500,
        "discord_message_id": "dc-1795559700-1",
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
        "classify_reason": "요청 키워드 감지",
        "hashtags": [
            "#figteaminfra"
        ],
        "mentions": [],
        "area": "inst-db01/mysql",
        "crosscheck_hints": [
            "sg-figteam-ha",
            "포트 3306"
        ],
        "source": "discord",
        "linked_goal_id": 2,
        "handled_by": "정다운",
        "replies": [
            {
                "id": "drep-1795570500000-1",
                "author": "정다운",
                "content": "보안그룹 sg-figteam-ha에 3306 허용 규칙 추가 완료했습니다.",
                "ts": 1795570500,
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
