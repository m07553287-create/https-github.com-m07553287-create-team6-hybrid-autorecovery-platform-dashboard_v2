#!/usr/bin/env python3
"""
과거 팀 프로젝트 히스토리(작업로그, Git 커밋, 디스코드 논의)를 협업 허브(Redis)에 시딩하는 스크립트.
날짜별(2026-11-23 ~ 2026-11-28) KST 타임스탬프를 부여하여
1. 공동 목표 (fw:goals:1, fw:goalorder:1)
2. 상황 공유 및 피드 스레드 (fw:shares:1)
3. Discord 수신 과제함 (fw:discord:inbox:1, fw:discord:order:1)
에 데이터를 주입합니다.
"""

import os
import sys
import json
import datetime

def to_ts(dt_str: str) -> int:
    d = datetime.datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
    d = d.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=9)))
    return int(d.timestamp())

def seed(r, team_id: int = 1):
    print(f"[*] Starting historical data seeding for team_id={team_id}...")

    # -------------------------------------------------------------
    # 1. 공동 목표 (fw:goals:1, fw:goalorder:1)
    # -------------------------------------------------------------
    goals = [
        {
            "id": 1,
            "title": "온프렘 K3s · OpenStack 기반 민원 24시 접수처 무중단 자가치유(L1) 구축",
            "area": "inst-cp1/k8s",
            "owner": "이근규",
            "status": "done",
            "status_label": "달성완료",
            "target_date": "2026-11-26",
            "note": "ArgoCD RollingUpdate 무중단 배포 및 HPA/PDB 안정화 검증 완료 (파드 장애 시 60초 내 자동 치유)",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
            "updated_by": "이근규",
            "access_key": "LK85PRGR",
            "created_at": to_ts("2026-11-23 10:00:00"),
            "updated_at": to_ts("2026-11-26 15:00:00"),
        },
        {
            "id": 2,
            "title": "온프렘 ➔ AWS 간 MySQL 8.4 GTID 반동기 복제 및 Warm-Standby DR(L2) 연동",
            "area": "inst-db01/mysql",
            "owner": "정다운",
            "status": "done",
            "status_label": "달성완료",
            "target_date": "2026-11-27",
            "note": "온프렘 db-01(10.10.2.10)과 AWS t8-vm2 간 semi-sync 복제 및 RTO < 60초, RPO = 0 달성",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-4/a1",
            "updated_by": "정다운",
            "access_key": "RBPBW7L9",
            "created_at": to_ts("2026-11-24 11:00:00"),
            "updated_at": to_ts("2026-11-27 16:30:00"),
        },
        {
            "id": 3,
            "title": "하이브리드 클라우드 3사(온프렘·KT Cloud·AWS) 통합 관제 및 4분할 DR 워룸 구현",
            "area": "openstack/core",
            "owner": "정다운",
            "status": "done",
            "status_label": "달성완료",
            "target_date": "2026-11-28",
            "note": "실시간 텔레메트리 1초 고속 관제, 3분할/4분할 터미널 실시간 연동 및 RTO 자동 계측",
            "cfg_url": "https://figteam.ktci5.kr/term/",
            "updated_by": "정다운",
            "access_key": "RBPBW7L9",
            "created_at": to_ts("2026-11-25 14:00:00"),
            "updated_at": to_ts("2026-11-28 23:00:00"),
        },
        {
            "id": 4,
            "title": "GitOps 무중단 CI/CD 파이프라인 및 컨테이너 이미지 자동 승격",
            "area": "general",
            "owner": "정혜빈",
            "status": "done",
            "status_label": "달성완료",
            "target_date": "2026-11-26",
            "note": "GitHub Actions 민원 앱 자동 빌드, GHCR sha 태그 자동 갱신 및 ArgoCD 동기화 파이프라인 수립",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
            "updated_by": "정혜빈",
            "access_key": "HB94BINI",
            "created_at": to_ts("2026-11-23 15:00:00"),
            "updated_at": to_ts("2026-11-26 14:00:00"),
        },
        {
            "id": 5,
            "title": "AWS 관제 스택 보안 격리 정책 수립 및 메트릭 L1/L2 지표 수집 체계 완성",
            "area": "inst-awsdr/dr",
            "owner": "백승호",
            "status": "done",
            "status_label": "달성완료",
            "target_date": "2026-11-27",
            "note": "Prometheus NodePort 30091 kube-state-metrics 수집 및 C1 라벨 규격 100% 준수",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
            "updated_by": "백승호",
            "access_key": "BS0038SK",
            "created_at": to_ts("2026-11-24 16:00:00"),
            "updated_at": to_ts("2026-11-27 18:00:00"),
        },
    ]

    goals_key = f"fw:goals:{team_id}"
    order_key = f"fw:goalorder:{team_id}"
    p = r.pipeline()
    for g in goals:
        p.hset(goals_key, str(g["id"]), json.dumps(g, ensure_ascii=False))
    # Order: 3, 2, 1, 5, 4 (최신 및 핵심 순서)
    p.delete(order_key)
    for gid in [3, 2, 1, 5, 4]:
        p.rpush(order_key, str(gid))
    p.set("fw:seq:goal", max(g["id"] for g in goals))
    p.execute()
    print(f"  [+] Seeded {len(goals)} goals.")

    # -------------------------------------------------------------
    # 2. 상황 공유 피드 (fw:shares:1)
    # -------------------------------------------------------------
    shares = [
        # 가장 최근 (11-28 저녁)
        {
            "id": 7,
            "ts": to_ts("2026-11-28 17:00:00"),
            "area": "openstack/core",
            "status": "done",
            "status_label": "완료",
            "title": "DR 모의 시나리오 4분할 통합 워룸 및 실시간 텔레메트리 연동 완료",
            "summary": "온프렘/오픈스택 장애 주입부터 AWS 절체까지 한눈에 관제 가능한 4분할 터미널 워룸 팝업 구축 및 RTO 자동 계측 기능 연동 완료",
            "check_request": "최종 발표 시연 런북 리허설 점검 요청",
            "cfg_url": "https://figteam.ktci5.kr/term/",
            "goal_id": 3,
            "goal_title": "하이브리드 클라우드 3사(온프렘·KT Cloud·AWS) 통합 관제 및 4분할 DR 워룸 구현",
            "author": "정다운",
            "access_key": "RBPBW7L9",
            "source": "web",
            "crosscheck_hints": ["워룸 4분할 xterm 연결", "RTO 60초 이내 검증"],
            "discord_sent": True,
            "replies": [
                {
                    "id": f"srep-{to_ts('2026-11-28 17:20:00')}000-1",
                    "author": "이근규",
                    "content": "워룸 동시 연결 및 RTO 실측 42초 내외로 아주 안정적입니다. 수고하셨습니다!",
                    "ts": to_ts("2026-11-28 17:20:00"),
                    "source": "discord",
                    "discord_message_id": "",
                },
                {
                    "id": f"srep-{to_ts('2026-11-28 17:30:00')}000-2",
                    "author": "백승호",
                    "content": "관제 지표 그래프도 실시간으로 잘 따라옵니다.",
                    "ts": to_ts("2026-11-28 17:30:00"),
                    "source": "web",
                    "discord_message_id": "",
                },
            ],
            "updated_at": to_ts("2026-11-28 17:30:00"),
            "handled_by": "정다운 (RBPBW7L9)",
        },
        # 11-27 15:10
        {
            "id": 6,
            "ts": to_ts("2026-11-27 15:10:00"),
            "area": "inst-awsdr/dr",
            "status": "done",
            "status_label": "완료",
            "title": "온프렘-AWS 관제 스택 및 Prometheus L1/L2 지표 수집 체계 구축",
            "summary": "온프렘 kube-state-metrics NodePort 30091 추가 및 C1 라벨 규격(service: minwon-app) 17건 전원 준수. 관제 실시간 지표 연계",
            "check_request": "포털 관제 대시보드 지표 렌더링 확인 요청",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-3/a1",
            "goal_id": 5,
            "goal_title": "AWS 관제 스택 보안 격리 정책 수립 및 메트릭 L1/L2 지표 수집 체계 완성",
            "author": "백승호",
            "access_key": "BS0038SK",
            "source": "web",
            "crosscheck_hints": ["C1 라벨 위반 0건", "NodePort 30091"],
            "discord_sent": True,
            "replies": [
                {
                    "id": f"srep-{to_ts('2026-11-27 15:40:00')}000-1",
                    "author": "정다운",
                    "content": "포털 상단 텔레메트리 펄스 및 대시보드 연동 완료 확인했습니다.",
                    "ts": to_ts("2026-11-27 15:40:00"),
                    "source": "web",
                    "discord_message_id": "",
                }
            ],
            "updated_at": to_ts("2026-11-27 15:40:00"),
            "handled_by": "백승호",
        },
        # 11-26 15:13
        {
            "id": 5,
            "ts": to_ts("2026-11-26 15:13:00"),
            "area": "inst-db01/mysql",
            "status": "done",
            "status_label": "완료",
            "title": "온프렘 db-01(MySQL 8.4) 아키텍처 일원화 및 K8s StatefulSet 정리",
            "summary": "민원 24시 접수처 DB를 독립 VM db-01(10.10.2.10)로 일원화하고, K8s minwon-sample 매니페스트에서 불필요한 StatefulSet prune 완료. GTID 및 세미싱크 복제 준비 완료",
            "check_request": "minwon-app 파드에서 db-01 3306 포트 헬스체크 확인 요청",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-4/a1",
            "goal_id": 2,
            "goal_title": "온프렘 ➔ AWS 간 MySQL 8.4 GTID 반동기 복제 및 Warm-Standby DR(L2) 연동",
            "author": "정다운",
            "access_key": "RBPBW7L9",
            "source": "web",
            "crosscheck_hints": ["10.10.2.10:3306 포트 오픈", "GTID ON"],
            "discord_sent": True,
            "replies": [
                {
                    "id": f"srep-{to_ts('2026-11-26 15:30:00')}000-1",
                    "author": "이근규",
                    "content": "k8s-cp1에서 curl /healthz 응답 {status: ready, db: ok} 정상 확인 완료했습니다.",
                    "ts": to_ts("2026-11-26 15:30:00"),
                    "source": "web",
                    "discord_message_id": "",
                }
            ],
            "updated_at": to_ts("2026-11-26 15:30:00"),
            "handled_by": "정다운 (RBPBW7L9)",
        },
        # 11-26 11:30
        {
            "id": 4,
            "ts": to_ts("2026-11-26 11:30:00"),
            "area": "inst-cp1/k8s",
            "status": "done",
            "status_label": "완료",
            "title": "ArgoCD ON 유지 상태에서 런타임 Unready 장애 주입 및 L1 자가치유 구현",
            "summary": "K8s 노드 및 파드 장애 시뮬레이션 시 ArgoCD SelfHeal과 HPA/PDB 연동으로 무중단 60초 내 자가치유 완료 확인 (PR #53 머지 완료)",
            "check_request": "시연 콘솔(democonsole) 연동 확인 요청",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-2/a1",
            "goal_id": 1,
            "goal_title": "온프렘 K3s · OpenStack 기반 민원 24시 접수처 무중단 자가치유(L1) 구축",
            "author": "이근규",
            "access_key": "LK85PRGR",
            "source": "web",
            "crosscheck_hints": ["ArgoCD selfHeal=true", "PDB maxUnavailable=0"],
            "discord_sent": True,
            "replies": [
                {
                    "id": f"srep-{to_ts('2026-11-26 12:00:00')}000-1",
                    "author": "정다운",
                    "content": "democonsole v0.5 UI에 L1/L2 복구 상태 및 타임라인 계측 연동 반영했습니다.",
                    "ts": to_ts("2026-11-26 12:00:00"),
                    "source": "web",
                    "discord_message_id": "",
                }
            ],
            "updated_at": to_ts("2026-11-26 12:00:00"),
            "handled_by": "이근규",
        },
        # 11-25 15:40
        {
            "id": 3,
            "ts": to_ts("2026-11-25 15:40:00"),
            "area": "general",
            "status": "done",
            "status_label": "완료",
            "title": "GitHub Actions 이미지 빌드 및 온프렘·DR 배포 파일 sha 자동 갱신 CI/CD 연동",
            "summary": "민원 앱 PR/머지 시 GHCR 컨테이너 이미지 자동 빌드 후 deploy/overlays/onprem 이미지 태그 자동 갱신 워크플로우 반영 완료",
            "check_request": "k8s-cp1 ArgoCD 자동 Sync 동작 확인 요청",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-5/a1",
            "goal_id": 4,
            "goal_title": "GitOps 무중단 CI/CD 파이프라인 및 컨테이너 이미지 자동 승격",
            "author": "정혜빈",
            "access_key": "HB94BINI",
            "source": "web",
            "crosscheck_hints": ["GHCR push", "sha tag sync"],
            "discord_sent": True,
            "replies": [
                {
                    "id": f"srep-{to_ts('2026-11-25 16:00:00')}000-1",
                    "author": "이근규",
                    "content": "ArgoCD에서 sha 태그 감지 후 RollingUpdate 정상 동작 확인했습니다.",
                    "ts": to_ts("2026-11-25 16:00:00"),
                    "source": "web",
                    "discord_message_id": "",
                }
            ],
            "updated_at": to_ts("2026-11-25 16:00:00"),
            "handled_by": "정혜빈",
        },
        # 11-24 14:20
        {
            "id": 2,
            "ts": to_ts("2026-11-24 14:20:00"),
            "area": "inst-db01/mysql",
            "status": "done",
            "status_label": "완료",
            "title": "온프렘 오픈스택 인프라·DB 원본 구축 및 사이트 연계 규격 확정",
            "summary": "OpenStack db-01(10.10.2.10) MySQL 8.4 설치 완료 및 KT Cloud WireGuard 터널 10.200.0.0/24 통신 경로 검증 완료",
            "check_request": "KT Edge 및 AWS 라우팅 테이블 반영 확인 요청",
            "cfg_url": "https://figteam.ktci5.kr/#cfg/inst/inst-4/a1",
            "goal_id": 2,
            "goal_title": "온프렘 ➔ AWS 간 MySQL 8.4 GTID 반동기 복제 및 Warm-Standby DR(L2) 연동",
            "author": "정다운",
            "access_key": "RBPBW7L9",
            "source": "web",
            "crosscheck_hints": ["WireGuard 10.200.0.0/24", "mysql-8.4"],
            "discord_sent": True,
            "replies": [
                {
                    "id": f"srep-{to_ts('2026-11-24 14:30:00')}000-1",
                    "author": "최진태",
                    "content": "KT Edge WG 라우팅 10.200.0.1 핑 확인되었습니다.",
                    "ts": to_ts("2026-11-24 14:30:00"),
                    "source": "discord",
                    "discord_message_id": "",
                },
                {
                    "id": f"srep-{to_ts('2026-11-24 14:40:00')}000-2",
                    "author": "정다운",
                    "content": "확인 감사합니다. 복제 계정 생성 진행하겠습니다.",
                    "ts": to_ts("2026-11-24 14:40:00"),
                    "source": "web",
                    "discord_message_id": "",
                },
            ],
            "updated_at": to_ts("2026-11-24 14:40:00"),
            "handled_by": "정다운",
        },
    ]

    # 최신순 정렬 (ts 내림차순)
    shares.sort(key=lambda s: s["ts"], reverse=True)
    shares_key = f"fw:shares:{team_id}"
    p = r.pipeline()
    p.delete(shares_key)
    for s in shares:
        p.rpush(shares_key, json.dumps(s, ensure_ascii=False))
    p.set("fw:seq:share", max(s["id"] for s in shares))
    p.execute()
    print(f"  [+] Seeded {len(shares)} shares.")

    # -------------------------------------------------------------
    # 3. Discord 수신 과제함 (fw:discord:inbox:1, fw:discord:order:1)
    # -------------------------------------------------------------
    inbox_items = [
        {
            "id": 4,
            "ts": to_ts("2026-11-28 11:20:00"),
            "updated_at": to_ts("2026-11-28 11:35:00"),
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
            "hashtags": ["#figteaminfra"],
            "mentions": [],
            "area": "openstack/core",
            "crosscheck_hints": ["대시보드 FHD 고정", "LIVE 1s 토글"],
            "source": "discord",
            "linked_goal_id": 3,
            "handled_by": "정다운 (RBPBW7L9)",
            "replies": [
                {
                    "id": f"drep-{to_ts('2026-11-28 11:35:00')}000-1",
                    "author": "이근규",
                    "content": "대시보드 5대 인프라 카드 및 텔레메트리 1초 갱신 정상 작동 확인했습니다.",
                    "ts": to_ts("2026-11-28 11:35:00"),
                    "source": "discord",
                    "discord_message_id": "",
                }
            ],
        },
        {
            "id": 3,
            "ts": to_ts("2026-11-27 16:45:00"),
            "updated_at": to_ts("2026-11-27 16:45:00"),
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
            "hashtags": ["#figteaminfra"],
            "mentions": [],
            "area": "general",
            "crosscheck_hints": ["GitHub Token", "ArgoCD Webhook"],
            "source": "discord",
            "linked_goal_id": 4,
            "handled_by": "정혜빈",
            "replies": [],
        },
        {
            "id": 2,
            "ts": to_ts("2026-11-26 14:00:00"),
            "updated_at": to_ts("2026-11-26 14:25:00"),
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
            "hashtags": ["#figteaminfra"],
            "mentions": [],
            "area": "inst-cp1/k8s",
            "crosscheck_hints": ["CoreDNS 지연시간", "k3s pods"],
            "source": "discord",
            "linked_goal_id": 1,
            "handled_by": "백승호",
            "replies": [
                {
                    "id": f"drep-{to_ts('2026-11-26 14:25:00')}000-1",
                    "author": "백승호",
                    "content": "Prometheus coredns_dns_request_duration_seconds 지표 정상 범위(5ms 이하) 확인 완료했습니다.",
                    "ts": to_ts("2026-11-26 14:25:00"),
                    "source": "web",
                    "discord_message_id": "",
                }
            ],
        },
        {
            "id": 1,
            "ts": to_ts("2026-11-25 10:15:00"),
            "updated_at": to_ts("2026-11-25 10:35:00"),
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
            "hashtags": ["#figteaminfra"],
            "mentions": [],
            "area": "inst-db01/mysql",
            "crosscheck_hints": ["sg-figteam-ha", "포트 3306"],
            "source": "discord",
            "linked_goal_id": 2,
            "handled_by": "정다운",
            "replies": [
                {
                    "id": f"drep-{to_ts('2026-11-25 10:35:00')}000-1",
                    "author": "정다운",
                    "content": "보안그룹 sg-figteam-ha에 3306 허용 규칙 추가 완료했습니다.",
                    "ts": to_ts("2026-11-25 10:35:00"),
                    "source": "web",
                    "discord_message_id": "",
                }
            ],
        },
    ]

    # 최신순 정렬 (ts 내림차순)
    inbox_items.sort(key=lambda x: x["ts"], reverse=True)
    inbox_key = f"fw:discord:inbox:{team_id}"
    inbox_order_key = f"fw:discord:order:{team_id}"
    p = r.pipeline()
    p.delete(inbox_key)
    p.delete(inbox_order_key)
    for item in inbox_items:
        p.hset(inbox_key, str(item["id"]), json.dumps(item, ensure_ascii=False))
        p.rpush(inbox_order_key, str(item["id"]))
    p.set("fw:seq:discord_inbox", max(item["id"] for item in inbox_items))
    p.execute()
    print(f"  [+] Seeded {len(inbox_items)} discord inbox items.")

    print("[*] Historical data seeding completed successfully!")

if __name__ == "__main__":
    import redis
    redis_url = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
    redis_password = os.environ.get("REDIS_PASSWORD")
    if not redis_password and os.path.exists("/etc/figteam-wiki/env"):
        for line in open("/etc/figteam-wiki/env"):
            if line.startswith("REDIS_PASSWORD="):
                redis_password = line.split("=", 1)[1].strip()
    r = redis.Redis.from_url(redis_url, password=redis_password or None, decode_responses=True, socket_timeout=5)
    seed(r, team_id=1)
