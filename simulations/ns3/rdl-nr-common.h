/* -*- Mode:C++; c-file-style:"gnu"; indent-tabs-mode:nil; -*- */
/**
 * =========================================================================================
 * Projeto: xApp RDL (Resource and Decision Layer) - Fase 1 (H-RDL)
 * Arquivo: rdl-nr-common.h
 *
 * Infraestrutura comum dos cenários ns-3.48 + 5G-LENA v5.1:
 *   1. RdlBuildNrNetwork / RdlInstallDownlinkUdp: rede NR funcional (EPC, host remoto,
 *      IPs, attach ao gNB mais próximo, X2 entre gNBs) e tráfego UDP downlink.
 *   2. RdlActuation: aplica na RAN, durante a simulação, as ações de controle de um
 *      cronograma CSV (time_s,gnb,parameter,value,ue,xapp_id,action_id):
 *        PRB_QUOTA -> máscara de RBGs do escalonador (SetDlNotchedRbgMask)
 *        TX_POWER  -> potência de transmissão do gNB (NrGnbPhy::SetTxPower)
 *        HANDOVER  -> handover X2 dos UEs servidos pelo gNB de origem (NrHelper::HandoverRequest)
 *        CELL_STATE-> 0: célula "desligada", emulada com potência mínima (-30 dBm), porque o
 *                     5G-LENA v5.1 não tem desligamento de célula; os UEs dela entram em falha
 *                     de enlace (RLF, T310/N310) e se reconectam à célula vizinha mais forte.
 *                     1: restaura a potência
 *      Não há lógica de decisão nem de segurança aqui: o cronograma vem do baseline
 *      avaliado (B0..B3). Cada ação aplicada é registrada em rdl_actuation_log.csv.
 *   3. RdlKpiSampler: série temporal de vazão e atraso por célula, medida nos UdpServer
 *      dos UEs (rdl_kpi_timeseries.csv), com progresso impresso ao vivo.
 *   4. Malha fechada (docs/16 §3.1): com a variável de ambiente RDL_CONTROL_SOCKET apontando
 *      para um socket Unix aberto pelo orquestrador (scripts/closed_loop/orchestrator.py),
 *      RdlActuation não lê cronograma. A cada janela de decisão (RDL_DECISION_WINDOW, padrão
 *      0,2 s simulados) o ns-3 envia o KPM da janela em uma linha JSON, bloqueia até receber
 *      as ações (linhas "ACT gnb parametro valor ue xapp_id action_id" e "END") e as aplica no
 *      mesmo instante simulado. O tempo de parede gasto fora do ns-3 não altera o tempo simulado.
 * Saídas em std::cout (NS_LOG é removido no perfil otimizado).
 * =========================================================================================
 */
#ifndef RDL_NR_COMMON_H
#define RDL_NR_COMMON_H

#include "ns3/antenna-module.h"
#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/internet-module.h"
#include "ns3/network-module.h"
#include "ns3/nr-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/seq-ts-header.h"

#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace ns3
{

// ---------------------------------------------------------------------------------------
// Aquecimento do AD e do QP originais (docs/16 §10.24): tráfego de subida e degradações controladas
// ---------------------------------------------------------------------------------------
// Opcionais e desligados por padrão (0): só as execuções de aquecimento os ligam, pela linha de comando
// (--RdlUlIntervalMs=..., --RdlDegradeEvents=...), que fica no manifesto da execução.
static GlobalValue g_rdlUlIntervalMs("RdlUlIntervalMs",
                                     "Intervalo (ms) do UDP de subida de cada UE até o host remoto; 0 desliga",
                                     UintegerValue(0), MakeUintegerChecker<uint32_t>());
static GlobalValue g_rdlUlPacketSize("RdlUlPacketSize", "Tamanho (bytes) do pacote UDP de subida",
                                     UintegerValue(512), MakeUintegerChecker<uint32_t>(12, 65000));
static GlobalValue g_rdlDegradeEvents("RdlDegradeEvents",
                                      "Degradações controladas: o UE se desloca para longe do gNB mais próximo e "
                                      "volta; 0 desliga",
                                      UintegerValue(0), MakeUintegerChecker<uint32_t>());
static GlobalValue g_rdlDegradeSpanS("RdlDegradeSpanS", "As degradações começam entre 2 s e este instante (s)",
                                     DoubleValue(25.0), MakeDoubleChecker<double>(3.0));
static GlobalValue g_rdlDegradeDurS("RdlDegradeDurS", "Duração de cada degradação (s)", DoubleValue(3.0),
                                    MakeDoubleChecker<double>(0.2));
static GlobalValue g_rdlDegradeDistM("RdlDegradeDistM", "Deslocamento do UE durante a degradação (m)",
                                     DoubleValue(250.0), MakeDoubleChecker<double>(1.0));

/** Servidores de subida e janelas de degradação por nó de UE (lidos pelo KPM da malha fechada). */
struct RdlWarmupRegistry
{
    std::map<uint32_t, Ptr<UdpServer>> ulServer;
    uint32_t ulPacketSize{0};
    std::map<uint32_t, std::vector<std::pair<double, double>>> degraded;
};

inline RdlWarmupRegistry&
RdlWarmup()
{
    static RdlWarmupRegistry r;
    return r;
}

// ---------------------------------------------------------------------------------------
// Escalonador PF com peso ajustável em execução (SCHEDULER_WEIGHT; docs/16 §10.17)
// ---------------------------------------------------------------------------------------
/**
 * OFDMA-PF do 5G-LENA cujo índice de justiça (FairnessIndex, alfa da métrica PF: potencial^alfa / vazão média;
 * 1 = PF clássico, 0 = vazão igual entre os UEs) muda durante a simulação. O atributo do 5G-LENA só vale para UEs
 * criados depois; esta classe guarda os UEs que cria e atualiza o alfa deles também.
 */
class RdlSchedulerOfdmaPF : public NrMacSchedulerOfdmaPF
{
  public:
    static TypeId GetTypeId()
    {
        static TypeId tid = TypeId("ns3::RdlSchedulerOfdmaPF")
                                .SetParent<NrMacSchedulerOfdmaPF>()
                                .AddConstructor<RdlSchedulerOfdmaPF>();
        return tid;
    }

    void SetFairness(double alpha)
    {
        SetAttribute("FairnessIndex", DoubleValue(alpha));
        for (auto it = m_ues.begin(); it != m_ues.end();)
        {
            if (auto ue = it->lock())
            {
                ue->m_alpha = static_cast<float>(alpha);
                ++it;
            }
            else
            {
                it = m_ues.erase(it);
            }
        }
    }

  protected:
    std::shared_ptr<NrMacSchedulerUeInfo> CreateUeRepresentation(
        const NrMacCschedSapProvider::CschedUeConfigReqParameters& params) const override
    {
        auto ue = NrMacSchedulerOfdmaPF::CreateUeRepresentation(params);
        m_ues.push_back(std::static_pointer_cast<NrMacSchedulerUeInfoPF>(ue));
        return ue;
    }

  private:
    mutable std::vector<std::weak_ptr<NrMacSchedulerUeInfoPF>> m_ues;
};

NS_OBJECT_ENSURE_REGISTERED(RdlSchedulerOfdmaPF);

// ---------------------------------------------------------------------------------------
// Handover automático com margem ajustável em execução (A3_OFFSET; MRO, docs/16 §10.17)
// ---------------------------------------------------------------------------------------
/**
 * Evento A3 com a margem decidida na gNB. O NrA3RsrpHandoverAlgorithm do 5G-LENA põe a histerese na configuração
 * de medição enviada ao UE no início da simulação, e ela não muda depois. Aqui o UE relata o A3 sem margem
 * (deslocamento e histerese 0, TTT de 256 ms, relatório a cada 240 ms enquanto a condição dura), e a gNB só pede o
 * handover se a melhor vizinha superar a servidora por OffsetDb, que a RDL ajusta durante a simulação (A3_OFFSET).
 */
class RdlMroHandoverAlgorithm : public NrHandoverAlgorithm
{
  public:
    RdlMroHandoverAlgorithm()
        : m_sapUser(nullptr)
    {
        m_sapProvider = new MemberNrHandoverManagementSapProvider<RdlMroHandoverAlgorithm>(this);
    }

    ~RdlMroHandoverAlgorithm() override
    {
    }

    static TypeId GetTypeId()
    {
        static TypeId tid = TypeId("ns3::RdlMroHandoverAlgorithm")
                                .SetParent<NrHandoverAlgorithm>()
                                .AddConstructor<RdlMroHandoverAlgorithm>()
                                .AddAttribute("OffsetDb",
                                              "Margem do A3 (dB): a vizinha precisa superar a servidora por ela",
                                              DoubleValue(3.0),
                                              MakeDoubleAccessor(&RdlMroHandoverAlgorithm::m_offsetDb),
                                              MakeDoubleChecker<double>(0.0, 15.0));
        return tid;
    }

    void SetNrHandoverManagementSapUser(NrHandoverManagementSapUser* s) override
    {
        m_sapUser = s;
    }

    NrHandoverManagementSapProvider* GetNrHandoverManagementSapProvider() override
    {
        return m_sapProvider;
    }

    void SetOffsetDb(double db)
    {
        m_offsetDb = db;
    }

    double GetOffsetDb() const
    {
        return m_offsetDb;
    }

    friend class MemberNrHandoverManagementSapProvider<RdlMroHandoverAlgorithm>;

  protected:
    void DoInitialize() override
    {
        NrRrcSap::ReportConfigEutra reportConfig;
        reportConfig.eventId = NrRrcSap::ReportConfigEutra::EVENT_A3;
        reportConfig.a3Offset = 0;
        reportConfig.hysteresis = 0;
        reportConfig.timeToTrigger = 256;
        reportConfig.reportOnLeave = false;
        reportConfig.triggerQuantity = NrRrcSap::ReportConfigEutra::RSRP;
        reportConfig.reportInterval = NrRrcSap::ReportConfigEutra::MS240;
        m_measIds = m_sapUser->AddUeMeasReportConfigForHandover(reportConfig);
        NrHandoverAlgorithm::DoInitialize();
    }

    void DoDispose() override
    {
        delete m_sapProvider;
    }

    void DoReportUeMeas(uint16_t rnti, NrRrcSap::MeasResults measResults) override
    {
        if (std::find(m_measIds.begin(), m_measIds.end(), measResults.measId) == m_measIds.end() ||
            !measResults.haveMeasResultNeighCells || measResults.measResultListEutra.empty())
        {
            return;
        }
        uint16_t best = 0;
        uint8_t bestRsrp = 0;
        for (const auto& m : measResults.measResultListEutra)
        {
            if (m.haveRsrpResult && m.rsrpResult > bestRsrp)
            {
                best = m.physCellId;
                bestRsrp = m.rsrpResult;
            }
        }
        // faixa de RSRP do 3GPP: 1 dB por unidade
        if (best > 0 && static_cast<double>(bestRsrp) - measResults.measResultPCell.rsrpResult >= m_offsetDb)
        {
            m_sapUser->TriggerHandover(rnti, best);
        }
    }

  private:
    NrHandoverManagementSapUser* m_sapUser;
    NrHandoverManagementSapProvider* m_sapProvider;
    std::vector<uint8_t> m_measIds;
    double m_offsetDb{3.0};
};

NS_OBJECT_ENSURE_REGISTERED(RdlMroHandoverAlgorithm);

// ---------------------------------------------------------------------------------------
// Rede NR funcional
// ---------------------------------------------------------------------------------------

struct RdlNrNetwork
{
    Ptr<NrHelper> nrHelper;
    Ptr<NrPointToPointEpcHelper> epcHelper;
    NetDeviceContainer gnbDevs;
    NetDeviceContainer ueDevs;
    Ptr<Node> remoteHost;
    Ipv4InterfaceContainer ueIp;
};

/**
 * Instala gNBs e UEs NR (banda única), EPC, host remoto ligado ao PGW, IPs dos UEs,
 * attach ao gNB mais próximo e, com mais de um gNB, interfaces X2 (necessárias ao handover).
 * A mobilidade dos nós deve estar instalada antes.
 */
inline RdlNrNetwork
RdlBuildNrNetwork(NodeContainer gnbNodes,
                  NodeContainer ueNodes,
                  double centralFreq,
                  double bandwidth,
                  const std::string& channelScenario = "",
                  const std::string& handoverAlgo = "")
{
    RdlNrNetwork net;
    net.epcHelper = CreateObject<NrPointToPointEpcHelper>();
    Ptr<IdealBeamformingHelper> beamforming = CreateObject<IdealBeamformingHelper>();
    beamforming->SetAttribute("BeamformingMethod", TypeIdValue(DirectPathBeamforming::GetTypeId()));
    net.nrHelper = CreateObject<NrHelper>();
    net.nrHelper->SetBeamformingHelper(beamforming);
    net.nrHelper->SetEpcHelper(net.epcHelper);
    if (handoverAlgo == "mro")
    {
        // docs/16 §10.17: handover automático A3 com margem ajustável pela RDL (A3_OFFSET)
        net.nrHelper->SetHandoverAlgorithmType("ns3::RdlMroHandoverAlgorithm");
    }
    else if (!handoverAlgo.empty() && handoverAlgo != "none")
    {
        NS_FATAL_ERROR("handoverAlgo deve ser none ou mro");
    }

    net.nrHelper->SetUeAntennaAttribute("NumRows", UintegerValue(1));
    net.nrHelper->SetUeAntennaAttribute("NumColumns", UintegerValue(1));
    net.nrHelper->SetUeAntennaAttribute("AntennaElement", PointerValue(CreateObject<IsotropicAntennaModel>()));
    net.nrHelper->SetGnbAntennaAttribute("NumRows", UintegerValue(1));
    net.nrHelper->SetGnbAntennaAttribute("NumColumns", UintegerValue(1));
    net.nrHelper->SetGnbAntennaAttribute("AntennaElement", PointerValue(CreateObject<IsotropicAntennaModel>()));

    CcBwpCreator ccBwpCreator;
    CcBwpCreator::SimpleOperationBandConf bandConf(centralFreq, bandwidth, 1);
    OperationBandInfo band = ccBwpCreator.CreateOperationBandContiguousCc(bandConf);
    Ptr<NrChannelHelper> channelHelper = CreateObject<NrChannelHelper>();
    if (!channelScenario.empty())
    {
        // Cenário 3GPP do 5G-LENA (UMa, UMi-StreetCanyon, RMa, InH-*, NTN-Rural, NTN-Urban...).
        // Vazio: as fábricas padrão, como nos cenários S0–S7.
        channelHelper->ConfigureFactories(channelScenario, "Default", "ThreeGpp");
    }
    channelHelper->AssignChannelsToBands({band});
    BandwidthPartInfoPtrVector allBwps = CcBwpCreator::GetAllBwps({band});

    net.gnbDevs = net.nrHelper->InstallGnbDevice(gnbNodes, allBwps);
    net.ueDevs = net.nrHelper->InstallUeDevice(ueNodes, allBwps);

    InternetStackHelper internet;
    internet.Install(ueNodes);
    net.ueIp = net.epcHelper->AssignUeIpv4Address(NetDeviceContainer(net.ueDevs));

    if (gnbNodes.GetN() > 1)
    {
        net.nrHelper->AddX2Interface(gnbNodes);
    }
    net.nrHelper->AttachToClosestGnb(net.ueDevs, net.gnbDevs);

    Ptr<Node> pgw = net.epcHelper->GetPgwNode();
    NodeContainer remoteHostContainer;
    remoteHostContainer.Create(1);
    net.remoteHost = remoteHostContainer.Get(0);
    internet.Install(remoteHostContainer);

    PointToPointHelper p2ph;
    p2ph.SetDeviceAttribute("DataRate", DataRateValue(DataRate("100Gb/s")));
    p2ph.SetDeviceAttribute("Mtu", UintegerValue(2500));
    p2ph.SetChannelAttribute("Delay", TimeValue(MilliSeconds(1)));
    NetDeviceContainer internetDevices = p2ph.Install(pgw, net.remoteHost);

    Ipv4AddressHelper ipv4h;
    ipv4h.SetBase("1.0.0.0", "255.0.0.0");
    ipv4h.Assign(internetDevices);

    Ipv4StaticRoutingHelper routing;
    Ptr<Ipv4StaticRouting> remoteRouting = routing.GetStaticRouting(net.remoteHost->GetObject<Ipv4>());
    remoteRouting->AddNetworkRouteTo(Ipv4Address("7.0.0.0"), Ipv4Mask("255.0.0.0"), 1);
    for (uint32_t i = 0; i < ueNodes.GetN(); ++i)
    {
        Ptr<Ipv4StaticRouting> ueRouting = routing.GetStaticRouting(ueNodes.Get(i)->GetObject<Ipv4>());
        ueRouting->SetDefaultRoute(net.epcHelper->GetUeDefaultGatewayAddress(), 1);
    }
    return net;
}

/**
 * Aquecimento (docs/16 §10.24), chamado pela instalação do tráfego de descida:
 * - subida: com RdlUlIntervalMs > 0, um UdpClient em cada UE e um UdpServer no host remoto; o KPM reporta a vazão de
 *   subida por UE e por célula (thp_ul_mbps), a série que o QP original precisa;
 * - degradação controlada: RdlDegradeEvents episódios, cada um com UE, início (2 s a RdlDegradeSpanS) e duração
 *   sorteados pelo gerador do ns-3 (a semente da execução); no início, o UE se desloca RdlDegradeDistM metros para
 *   longe do gNB mais próximo (em 0,5 s, passo a passo) e volta no fim. O KPM marca o UE com gt_degraded enquanto dura: o rótulo real de
 *   anomalia do AD, no lugar da regra D3.
 */
inline void
RdlInstallWarmup(const RdlNrNetwork& net, NodeContainer ueNodes, ApplicationContainer& serverApps,
                 ApplicationContainer& clientApps, uint16_t basePort)
{
    UintegerValue ulInterval, ulSize, nEvents;
    DoubleValue span, dur, dist;
    GlobalValue::GetValueByName("RdlUlIntervalMs", ulInterval);
    GlobalValue::GetValueByName("RdlUlPacketSize", ulSize);
    GlobalValue::GetValueByName("RdlDegradeEvents", nEvents);
    GlobalValue::GetValueByName("RdlDegradeSpanS", span);
    GlobalValue::GetValueByName("RdlDegradeDurS", dur);
    GlobalValue::GetValueByName("RdlDegradeDistM", dist);
    RdlWarmupRegistry& reg = RdlWarmup();
    if (ulInterval.Get() > 0)
    {
        Ipv4Address remote = net.remoteHost->GetObject<Ipv4>()->GetAddress(1, 0).GetLocal();
        reg.ulPacketSize = static_cast<uint32_t>(ulSize.Get());
        for (uint32_t i = 0; i < ueNodes.GetN(); ++i)
        {
            uint16_t port = basePort + 2000 + i;
            UdpServerHelper server(port);
            ApplicationContainer s = server.Install(net.remoteHost);
            serverApps.Add(s);
            reg.ulServer[ueNodes.Get(i)->GetId()] = DynamicCast<UdpServer>(s.Get(0));
            UdpClientHelper client(remote, port);
            client.SetAttribute("MaxPackets", UintegerValue(0xFFFFFFFF));
            client.SetAttribute("Interval", TimeValue(MilliSeconds(ulInterval.Get())));
            client.SetAttribute("PacketSize", UintegerValue(ulSize.Get()));
            clientApps.Add(client.Install(ueNodes.Get(i)));
        }
        std::cout << "[RDL-AQ] subida: " << ueNodes.GetN() << " UE(s), " << ulSize.Get() << " B a cada "
                  << ulInterval.Get() << " ms" << std::endl;
    }
    if (nEvents.Get() > 0 && ueNodes.GetN() > 0)
    {
        Ptr<UniformRandomVariable> rv = CreateObject<UniformRandomVariable>();
        for (uint32_t k = 0; k < nEvents.Get(); ++k)
        {
            uint32_t i = static_cast<uint32_t>(rv->GetInteger(0, ueNodes.GetN() - 1));
            double t0 = rv->GetValue(2.0, std::max(2.5, span.Get()));
            double t1 = t0 + dur.Get();
            Ptr<Node> ue = ueNodes.Get(i);
            reg.degraded[ue->GetId()].emplace_back(t0, t1);
            auto shift = std::make_shared<Vector>(0.0, 0.0, 0.0);
            NetDeviceContainer gnbs = net.gnbDevs;
            double d = dist.Get();
            Simulator::Schedule(Seconds(t0), [ue, gnbs, d, shift]() {
                Ptr<MobilityModel> m = ue->GetObject<MobilityModel>();
                Vector p = m->GetPosition();
                Vector best;
                double bestD = std::numeric_limits<double>::infinity();
                for (uint32_t g = 0; g < gnbs.GetN(); ++g)
                {
                    Vector q = gnbs.Get(g)->GetNode()->GetObject<MobilityModel>()->GetPosition();
                    double dd = CalculateDistance(p, q);
                    if (dd < bestD)
                    {
                        bestD = dd;
                        best = q;
                    }
                }
                double dx = p.x - best.x, dy = p.y - best.y;
                double n = std::sqrt(dx * dx + dy * dy);
                *shift = n > 1e-6 ? Vector(d * dx / n, d * dy / n, 0.0) : Vector(d, 0.0, 0.0);
            });
            // Deslocamento gradual (kDegradeSteps passos de kDegradeStep, ida e volta): um salto de centenas de metros
            // num instante muda o atraso de propagação de uma vez, e o 5G-LENA aborta com "gNB transmission overlaps
            // in time with UE transmission" (S5, 400 m; docs/16 §10.24)
            const uint32_t kDegradeSteps = 25;
            const Time kDegradeStep = MilliSeconds(20);
            for (uint32_t s = 1; s <= kDegradeSteps; ++s)
            {
                Simulator::Schedule(Seconds(t0) + kDegradeStep * s, [ue, shift, kDegradeSteps]() {
                    Ptr<MobilityModel> m = ue->GetObject<MobilityModel>();
                    Vector p = m->GetPosition();
                    m->SetPosition(Vector(p.x + shift->x / kDegradeSteps, p.y + shift->y / kDegradeSteps, p.z));
                });
                Simulator::Schedule(Seconds(t1) + kDegradeStep * s, [ue, shift, kDegradeSteps]() {
                    Ptr<MobilityModel> m = ue->GetObject<MobilityModel>();
                    Vector p = m->GetPosition();
                    m->SetPosition(Vector(p.x - shift->x / kDegradeSteps, p.y - shift->y / kDegradeSteps, p.z));
                });
            }
        }
        std::cout << "[RDL-AQ] " << nEvents.Get() << " degradação(ões) controlada(s), " << dur.Get() << " s, "
                  << dist.Get() << " m" << std::endl;
    }
}

/**
 * Tráfego UDP downlink: um UdpServer por UE e um UdpClient no host remoto.
 * intervalOf(i) define o intervalo entre pacotes do UE i.
 */
inline void
RdlInstallDownlinkUdp(const RdlNrNetwork& net,
                      NodeContainer ueNodes,
                      ApplicationContainer& serverApps,
                      ApplicationContainer& clientApps,
                      uint16_t basePort,
                      const std::function<Time(uint32_t)>& intervalOf,
                      uint32_t packetSize)
{
    for (uint32_t i = 0; i < ueNodes.GetN(); ++i)
    {
        uint16_t port = basePort + i;
        UdpServerHelper server(port);
        serverApps.Add(server.Install(ueNodes.Get(i)));
        UdpClientHelper client(net.ueIp.GetAddress(i), port);
        client.SetAttribute("MaxPackets", UintegerValue(0xFFFFFFFF));
        client.SetAttribute("Interval", TimeValue(intervalOf(i)));
        client.SetAttribute("PacketSize", UintegerValue(packetSize));
        clientApps.Add(client.Install(net.remoteHost));
    }
    RdlInstallWarmup(net, ueNodes, serverApps, clientApps, basePort);
}

// ---------------------------------------------------------------------------------------
// Atuação na RAN a partir de um cronograma
// ---------------------------------------------------------------------------------------

class RdlActuation
{
  public:
    RdlActuation(Ptr<NrHelper> nrHelper, NetDeviceContainer gnbDevs, NetDeviceContainer ueDevs)
        : m_nrHelper(nrHelper),
          m_gnbDevs(gnbDevs),
          m_ueDevs(ueDevs)
    {
    }

    ~RdlActuation()
    {
        if (m_fd >= 0)
        {
            // Depois de Simulator::Destroy() o relógio não vale mais: usa o fechamento da última janela.
            SendLine("{\"type\":\"end\",\"t\":" + Num(m_lastWindowT, 3) + "}");
            close(m_fd);
            m_fd = -1;
        }
    }

    /**
     * Fatia (SST, 3GPP TS 23.501) do UE de índice u, reportada no KPM por UE ("sst") e no hello ("ue_sst"),
     * como a medida DRB.NetworkSlicing.SST do E2SM-KPM. Os cenários não configuram bearers por fatia: a fatia é a
     * classe de tráfego que o próprio cenário instala (URLLC, eMBB, mMTC). UE sem chamada: SST 1 (eMBB).
     */
    void SetUeSst(uint32_t u, uint32_t sst)
    {
        m_ueSst[u] = sst;
    }

    uint32_t UeSst(uint32_t u) const
    {
        auto it = m_ueSst.find(u);
        return it == m_ueSst.end() ? 1 : it->second;
    }

    /**
     * Fim do handover do UE u (traces HandoverEndOk/HandoverEndError do NrUeRrc): o UE volta a aceitar pedido de
     * handover (docs/16 §10.20).
     */
    static void HandoverEnded(RdlActuation* self, uint32_t u, uint64_t /*imsi*/, uint16_t /*cellId*/, uint16_t /*rnti*/)
    {
        self->m_hoPending.erase(u);
    }

    /**
     * Lê o cronograma e agenda cada ação. Retorna o número de ações agendadas.
     * Com RDL_CONTROL_SOCKET definido, entra em malha fechada (seção 4 do cabeçalho) e retorna 0.
     */
    uint32_t Load(const std::string& path)
    {
        const char* sock = std::getenv("RDL_CONTROL_SOCKET");
        if (sock != nullptr && sock[0] != '\0')
        {
            if (!path.empty())
            {
                NS_FATAL_ERROR("Malha fechada (RDL_CONTROL_SOCKET) e cronograma (--actionSchedule) são exclusivos");
            }
            StartControlLoop(sock);
            return 0;
        }
        if (path.empty())
        {
            std::cout << "[RDL-ACT] sem cronograma de ações: execução sem atuação na RAN" << std::endl;
            return 0;
        }
        std::ifstream in(path);
        if (!in.is_open())
        {
            NS_FATAL_ERROR("Cronograma de ações não encontrado: " << path);
        }
        m_log.open("rdl_actuation_log.csv");
        m_log << "time_s,gnb,cell_id,parameter,value,ue,xapp_id,action_id,status,detail\n";
        std::string line;
        uint32_t count = 0;
        std::getline(in, line); // cabeçalho
        while (std::getline(in, line))
        {
            if (line.empty() || line[0] == '#')
            {
                continue;
            }
            std::vector<std::string> f = Split(line);
            if (f.size() < 7)
            {
                NS_FATAL_ERROR("Linha inválida no cronograma: " << line);
            }
            Action a{std::stod(f[0]), static_cast<uint32_t>(std::stoul(f[1])), f[2], std::stod(f[3]),
                     std::stoi(f[4]), f[5], f[6]};
            Simulator::Schedule(Seconds(a.time), &RdlActuation::Apply, this, a);
            ++count;
        }
        std::cout << "[RDL-ACT] " << count << " ações agendadas a partir de " << path << std::endl;
        return count;
    }

  private:
    struct Action
    {
        double time;
        uint32_t gnb;
        std::string parameter;
        double value;
        int ue;
        std::string xapp;
        std::string id;
    };

    static std::vector<std::string> Split(const std::string& s)
    {
        std::vector<std::string> out;
        std::stringstream ss(s);
        std::string item;
        while (std::getline(ss, item, ','))
        {
            out.push_back(item);
        }
        return out;
    }

    uint16_t CellIdOf(uint32_t gnb) const
    {
        return DynamicCast<NrGnbNetDevice>(m_gnbDevs.Get(gnb))->GetCellId();
    }

    void Record(const Action& a, const std::string& status, const std::string& detail)
    {
        double now = Simulator::Now().GetSeconds();
        uint16_t cell = a.gnb < m_gnbDevs.GetN() ? CellIdOf(a.gnb) : 0;
        std::cout << "[RDL-ACT] t=" << std::fixed << std::setprecision(3) << now << "s gnb=" << a.gnb
                  << " cell=" << cell << " " << a.parameter << "=" << a.value << " xapp=" << a.xapp
                  << " id=" << a.id << " -> " << status << " (" << detail << ")" << std::endl;
        m_log << now << "," << a.gnb << "," << cell << "," << a.parameter << "," << a.value << "," << a.ue
              << "," << a.xapp << "," << a.id << "," << status << "," << detail << "\n";
        m_log.flush();
        if (m_fd >= 0)
        {
            m_outcomes.push_back("{\"id\":\"" + JsonEscape(a.id) + "\",\"status\":\"" + status + "\",\"detail\":\"" +
                                 JsonEscape(detail) + "\",\"t\":" + Num(now, 3) + "}");
        }
    }

    static std::string JsonEscape(const std::string& s)
    {
        std::string o;
        for (char c : s)
        {
            if (c == '"' || c == '\\')
            {
                o += '\\';
            }
            o += (c == '\n' ? ' ' : c);
        }
        return o;
    }

    void Apply(Action a)
    {
        if (a.gnb >= m_gnbDevs.GetN())
        {
            Record(a, "REJECTED_BY_TOPOLOGY", "gNB inexistente");
            return;
        }
        Ptr<NrGnbNetDevice> gnb = DynamicCast<NrGnbNetDevice>(m_gnbDevs.Get(a.gnb));
        uint32_t nBwp = gnb->GetCcMapSize();
        if (a.parameter == "TX_POWER")
        {
            for (uint32_t b = 0; b < nBwp; ++b)
            {
                NrHelper::GetGnbPhy(gnb, b)->SetTxPower(a.value);
            }
            std::ostringstream d;
            d << "TxPower=" << NrHelper::GetGnbPhy(gnb, 0)->GetTxPower() << " dBm";
            Record(a, "APPLIED", d.str());
        }
        else if (a.parameter == "PRB_QUOTA")
        {
            std::ostringstream d;
            for (uint32_t b = 0; b < nBwp; ++b)
            {
                Ptr<NrMacSchedulerNs3> sched = DynamicCast<NrMacSchedulerNs3>(NrHelper::GetScheduler(gnb, b));
                Ptr<NrGnbPhy> phy = NrHelper::GetGnbPhy(gnb, b);
                Ptr<NrGnbMac> mac = NrHelper::GetGnbMac(gnb, b);
                if (!sched)
                {
                    Record(a, "UNSUPPORTED", "escalonador sem máscara de RBG");
                    return;
                }
                uint32_t nRbg = phy->GetRbNum() / mac->GetNumRbPerRbg();
                double quota = std::min(100.0, std::max(0.0, a.value));
                uint32_t allowed = std::max<uint32_t>(1, static_cast<uint32_t>(std::lround(quota / 100.0 * nRbg)));
                std::vector<bool> mask(nRbg, false);
                std::fill(mask.begin(), mask.begin() + std::min(allowed, nRbg), true);
                sched->SetDlNotchedRbgMask(mask);
                d << "RBG " << allowed << "/" << nRbg << (a.value != quota ? " (fora de 0-100, limitado pela PHY)" : "");
                m_prbQuota[a.gnb] = quota;
            }
            Record(a, "APPLIED", d.str());
        }
        else if (a.parameter == "HANDOVER")
        {
            uint32_t target = static_cast<uint32_t>(a.value);
            if (target >= m_gnbDevs.GetN() || target == a.gnb)
            {
                Record(a, "REJECTED_BY_TOPOLOGY", "gNB de destino inválido");
                return;
            }
            uint16_t sourceCell = CellIdOf(a.gnb);
            uint16_t targetCell = CellIdOf(target);
            uint32_t moved = 0;
            uint32_t busy = 0;
            for (uint32_t u = 0; u < m_ueDevs.GetN(); ++u)
            {
                if (a.ue >= 0 && static_cast<uint32_t>(a.ue) != u)
                {
                    continue;
                }
                Ptr<NrUeNetDevice> ue = DynamicCast<NrUeNetDevice>(m_ueDevs.Get(u));
                Ptr<NrUeRrc> rrc = ue->GetRrc();
                if (rrc->GetCellId() == sourceCell && rrc->GetState() == NrUeRrc::CONNECTED_NORMALLY)
                {
                    // Handover anterior do mesmo UE ainda em curso (o RRC do UE continua CONNECTED_NORMALLY durante a
                    // preparação no gNB): um segundo pedido levaria o 5G-LENA a abortar em NrUeManager::PrepareHandover
                    // ("method unexpected in state HANDOVER_PREPARATION"). Um gNB real recusa; aqui também.
                    auto pending = m_hoPending.find(u);
                    if (pending != m_hoPending.end() && Simulator::Now() < pending->second)
                    {
                        ++busy;
                        continue;
                    }
                    if (m_hoTraced.insert(u).second)
                    {
                        rrc->TraceConnectWithoutContext("HandoverEndOk",
                                                        MakeBoundCallback(&RdlActuation::HandoverEnded, this, u));
                        rrc->TraceConnectWithoutContext("HandoverEndError",
                                                        MakeBoundCallback(&RdlActuation::HandoverEnded, this, u));
                    }
                    m_hoPending[u] = Simulator::Now() + kHandoverSpacing * moved + kHandoverPendingTimeout;
                    // Handovers escalonados (kHandoverSpacing por UE): disparar todos no mesmo
                    // instante leva o 5G-LENA v5.1 a abortar em NrSpectrumPhy::StartRxSrs
                    // ("Not allowed state for starting SRS reception").
                    m_nrHelper->HandoverRequest(kHandoverSpacing * moved, ue, gnb, targetCell);
                    ++moved;
                }
            }
            std::ostringstream d;
            d << moved << " UE(s) cell " << sourceCell << " -> " << targetCell << " (escalonados a cada "
              << kHandoverSpacing.GetMilliSeconds() << " ms)";
            if (busy > 0)
            {
                d << "; " << busy << " UE(s) recusado(s): UE em handover";
            }
            Record(a, moved > 0 ? "APPLIED" : (busy > 0 ? "REJECTED_BY_RAN" : "NO_EFFECT"), d.str());
        }
        else if (a.parameter == "CELL_STATE")
        {
            std::ostringstream d;
            if (a.value == 0.0)
            {
                if (m_savedTxPower.find(a.gnb) == m_savedTxPower.end())
                {
                    m_savedTxPower[a.gnb] = NrHelper::GetGnbPhy(gnb, 0)->GetTxPower();
                }
                for (uint32_t b = 0; b < nBwp; ++b)
                {
                    NrHelper::GetGnbPhy(gnb, b)->SetTxPower(kSleepTxPowerDbm);
                }
                d << "sleep emulado: TxPower=" << kSleepTxPowerDbm << " dBm";
                Record(a, "APPLIED", d.str());
            }
            else
            {
                auto it = m_savedTxPower.find(a.gnb);
                if (it == m_savedTxPower.end())
                {
                    Record(a, "NO_EFFECT", "célula já ativa");
                    return;
                }
                for (uint32_t b = 0; b < nBwp; ++b)
                {
                    NrHelper::GetGnbPhy(gnb, b)->SetTxPower(it->second);
                }
                d << "ativa: TxPower=" << it->second << " dBm";
                m_savedTxPower.erase(it);
                Record(a, "APPLIED", d.str());
            }
        }
        else if (a.parameter == "SCHEDULER_WEIGHT")
        {
            // Peso 1..100 -> índice de justiça do PF 0,01..1 (docs/16 §10.17); só com o RdlSchedulerOfdmaPF
            double weight = std::min(100.0, std::max(1.0, a.value));
            double alpha = weight / 100.0;
            for (uint32_t b = 0; b < nBwp; ++b)
            {
                Ptr<RdlSchedulerOfdmaPF> pf = DynamicCast<RdlSchedulerOfdmaPF>(NrHelper::GetScheduler(gnb, b));
                if (!pf)
                {
                    Record(a, "UNSUPPORTED", "escalonador sem peso ajustável (cenário com --scheduler=pf)");
                    return;
                }
                pf->SetFairness(alpha);
            }
            m_schedWeight[a.gnb] = weight;
            std::ostringstream d;
            d << "PF FairnessIndex=" << alpha;
            Record(a, "APPLIED", d.str());
        }
        else if (a.parameter == "A3_OFFSET")
        {
            PointerValue algo;
            gnb->GetAttribute("NrHandoverAlgorithm", algo);
            Ptr<RdlMroHandoverAlgorithm> mro = algo.Get<RdlMroHandoverAlgorithm>();
            if (!mro)
            {
                Record(a, "UNSUPPORTED", "sem handover automático ajustável (cenário com --handoverAlgo=mro)");
                return;
            }
            double db = std::min(15.0, std::max(0.0, a.value));
            mro->SetOffsetDb(db);
            m_a3Offset[a.gnb] = db;
            std::ostringstream d;
            d << "A3 offset=" << db << " dB";
            Record(a, "APPLIED", d.str());
        }
        else
        {
            Record(a, "UNSUPPORTED", "parâmetro sem mapeamento na RAN simulada");
        }
    }

    // ----------------------------------------------------------------------- malha fechada
    struct UeAcc
    {
        uint64_t packets{0};
        uint64_t bytes{0};
        double delaySumMs{0.0};
        double sinrSum{0.0}; // linear
        uint32_t sinrN{0};
        std::map<uint16_t, double> rsrp; // última RSRP (dBm) por célula medida
    };

    struct CellAcc
    {
        double usedReg{0.0};
        double availReg{0.0};
    };

    // Margem do A3 em vigor na gNB (RdlMroHandoverAlgorithm); NaN sem handover automático ajustável
    static double A3OffsetOf(Ptr<NrGnbNetDevice> gnb, uint32_t)
    {
        PointerValue algo;
        gnb->GetAttribute("NrHandoverAlgorithm", algo);
        Ptr<RdlMroHandoverAlgorithm> mro = algo.Get<RdlMroHandoverAlgorithm>();
        return mro ? mro->GetOffsetDb() : NAN;
    }

    static std::string Num(double v, int prec = 4)
    {
        if (!std::isfinite(v))
        {
            return "null";
        }
        std::ostringstream o;
        o << std::fixed << std::setprecision(prec) << v;
        return o.str();
    }

    void StartControlLoop(const std::string& sockPath)
    {
        const char* w = std::getenv("RDL_DECISION_WINDOW");
        m_window = (w != nullptr && w[0] != '\0') ? std::stod(w) : 0.2;
        m_fd = socket(AF_UNIX, SOCK_STREAM, 0);
        if (m_fd < 0)
        {
            NS_FATAL_ERROR("socket(): " << std::strerror(errno));
        }
        sockaddr_un addr{};
        addr.sun_family = AF_UNIX;
        std::strncpy(addr.sun_path, sockPath.c_str(), sizeof(addr.sun_path) - 1);
        if (connect(m_fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0)
        {
            NS_FATAL_ERROR("connect(" << sockPath << "): " << std::strerror(errno));
        }
        m_log.open("rdl_actuation_log.csv");
        m_log << "time_s,gnb,cell_id,parameter,value,ue,xapp_id,action_id,status,detail\n";

        for (uint32_t u = 0; u < m_ueDevs.GetN(); ++u)
        {
            m_ueOfNode[m_ueDevs.Get(u)->GetNode()->GetId()] = u;
            Ptr<NrUePhy> phy = NrHelper::GetUePhy(m_ueDevs.Get(u), 0);
            phy->TraceConnectWithoutContext("DlDataSinr", MakeBoundCallback(&RdlActuation::OnSinr, this, u));
            phy->TraceConnectWithoutContext("ReportUeMeasurements",
                                            MakeBoundCallback(&RdlActuation::OnMeas, this, u));
        }
        for (uint32_t g = 0; g < m_gnbDevs.GetN(); ++g)
        {
            Ptr<NrGnbNetDevice> gnb = DynamicCast<NrGnbNetDevice>(m_gnbDevs.Get(g));
            for (uint32_t b = 0; b < gnb->GetCcMapSize(); ++b)
            {
                NrHelper::GetGnbPhy(gnb, b)->TraceConnectWithoutContext(
                    "SlotDataStats", MakeBoundCallback(&RdlActuation::OnSlot, this, g));
            }
        }
        Config::Connect("/NodeList/*/ApplicationList/*/$ns3::UdpServer/RxWithoutAddress",
                        MakeCallback(&RdlActuation::OnRx, this));

        std::ostringstream h;
        h << "{\"type\":\"hello\",\"window\":" << Num(m_window, 3) << ",\"n_ues\":" << m_ueDevs.GetN()
          << ",\"gnbs\":[";
        for (uint32_t g = 0; g < m_gnbDevs.GetN(); ++g)
        {
            Ptr<NrGnbNetDevice> gnb = DynamicCast<NrGnbNetDevice>(m_gnbDevs.Get(g));
            h << (g ? "," : "") << "{\"gnb\":" << g << ",\"cell_id\":" << CellIdOf(g)
              << ",\"tx_power_dbm\":" << Num(NrHelper::GetGnbPhy(gnb, 0)->GetTxPower(), 2)
              << ",\"rbs\":" << NrHelper::GetGnbPhy(gnb, 0)->GetRbNum() << "}";
        }
        // Taxa oferecida por UE (Mb/s): soma dos UdpClient cujo destino é o IP do UE (PacketSize × 8 ÷ Interval).
        // O AD emulado do Traffic Steering original compara a vazão entregue com essa taxa (docs/16 §4.3);
        // vale para qualquer cenário, inclusive os que instalam o tráfego sem RdlInstallDownlinkUdp.
        std::map<uint32_t, uint32_t> ueOfIp;
        for (uint32_t u = 0; u < m_ueDevs.GetN(); ++u)
        {
            Ptr<Ipv4> ip = m_ueDevs.Get(u)->GetNode()->GetObject<Ipv4>();
            for (uint32_t i = 1; ip && i < ip->GetNInterfaces(); ++i)
            {
                for (uint32_t a = 0; a < ip->GetNAddresses(i); ++a)
                {
                    ueOfIp[ip->GetAddress(i, a).GetLocal().Get()] = u;
                }
            }
        }
        std::map<uint32_t, double> offered;
        for (uint32_t n = 0; n < NodeList::GetNNodes(); ++n)
        {
            Ptr<Node> node = NodeList::GetNode(n);
            for (uint32_t k = 0; k < node->GetNApplications(); ++k)
            {
                Ptr<UdpClient> cli = DynamicCast<UdpClient>(node->GetApplication(k));
                if (!cli)
                {
                    continue;
                }
                AddressValue remote;
                UintegerValue size;
                TimeValue interval;
                cli->GetAttribute("Remote", remote);
                cli->GetAttribute("PacketSize", size);
                cli->GetAttribute("Interval", interval);
                Address addr = remote.Get();
                Ipv4Address dst;
                if (InetSocketAddress::IsMatchingType(addr))
                {
                    dst = InetSocketAddress::ConvertFrom(addr).GetIpv4();
                }
                else if (Ipv4Address::IsMatchingType(addr))
                {
                    dst = Ipv4Address::ConvertFrom(addr);
                }
                else
                {
                    continue;
                }
                auto it = ueOfIp.find(dst.Get());
                double s = interval.Get().GetSeconds();
                if (it != ueOfIp.end() && s > 0)
                {
                    offered[it->second] += size.Get() * 8.0 / s / 1e6;
                }
            }
        }
        h << "],\"ue_offered_mbps\":{";
        bool first = true;
        for (const auto& [u, mbps] : offered)
        {
            h << (first ? "" : ",") << "\"" << u << "\":" << Num(mbps, 4);
            first = false;
        }
        h << "},\"ue_sst\":{";
        for (uint32_t u = 0; u < m_ueDevs.GetN(); ++u)
        {
            h << (u ? "," : "") << "\"" << u << "\":" << UeSst(u);
        }
        h << "}}";
        SendLine(h.str());
        Simulator::Schedule(Seconds(m_window), &RdlActuation::CloseWindow, this);
        std::cout << "[RDL-CTL] malha fechada: socket " << sockPath << ", janela " << m_window << " s"
                  << std::endl;
    }

    static void OnSinr(RdlActuation* self, uint32_t u, uint16_t, uint16_t, double sinr, uint16_t)
    {
        UeAcc& a = self->m_ueAcc[u];
        a.sinrSum += sinr;
        a.sinrN++;
    }

    static void OnMeas(RdlActuation* self, uint32_t u, uint16_t, uint16_t cellId, double rsrp, double rsrq, bool,
                       uint8_t)
    {
        self->m_lastRsrp[u][cellId] = rsrp;
        self->m_lastRsrq[u][cellId] = rsrq;
    }

    static void OnSlot(RdlActuation* self, uint32_t g, const SfnSf&, uint32_t, uint32_t usedReg, uint32_t,
                       uint32_t availableRb, uint32_t availableSym, uint16_t, uint16_t)
    {
        CellAcc& c = self->m_cellAcc[g];
        c.usedReg += usedReg;
        c.availReg += static_cast<double>(availableRb) * availableSym;
    }

    void OnRx(std::string context, Ptr<const Packet> packet)
    {
        uint32_t nodeId = std::stoul(context.substr(10, context.find('/', 10) - 10)); // "/NodeList/<id>/"
        auto it = m_ueOfNode.find(nodeId);
        if (it == m_ueOfNode.end())
        {
            return;
        }
        UeAcc& a = m_ueAcc[it->second];
        a.packets++;
        a.bytes += packet->GetSize();
        SeqTsHeader seqTs;
        Ptr<Packet> copy = packet->Copy();
        if (copy->GetSize() >= seqTs.GetSerializedSize() && copy->PeekHeader(seqTs))
        {
            a.delaySumMs += (Simulator::Now() - seqTs.GetTs()).GetSeconds() * 1000.0;
        }
    }

    int GnbOfCell(uint16_t cellId) const
    {
        for (uint32_t g = 0; g < m_gnbDevs.GetN(); ++g)
        {
            if (CellIdOf(g) == cellId)
            {
                return static_cast<int>(g);
            }
        }
        return -1;
    }

    std::string KpmJson()
    {
        double now = Simulator::Now().GetSeconds();
        std::map<uint32_t, uint32_t> nUes;
        std::map<uint32_t, UeAcc> perGnb;
        std::map<uint32_t, double> ulPerGnb;
        std::ostringstream ues;
        for (uint32_t u = 0; u < m_ueDevs.GetN(); ++u)
        {
            Ptr<NrUeRrc> rrc = DynamicCast<NrUeNetDevice>(m_ueDevs.Get(u))->GetRrc();
            uint16_t cell = rrc->GetCellId();
            int g = GnbOfCell(cell);
            bool connected = rrc->GetState() == NrUeRrc::CONNECTED_NORMALLY;
            const UeAcc& a = m_ueAcc[u];
            if (g >= 0 && connected)
            {
                nUes[g]++;
                UeAcc& pg = perGnb[g];
                pg.packets += a.packets;
                pg.bytes += a.bytes;
                pg.delaySumMs += a.delaySumMs;
            }
            double thp = a.bytes * 8.0 / (m_window * 1e6);
            double delay = a.packets ? a.delaySumMs / a.packets : NAN;
            double sinrDb = a.sinrN ? 10.0 * std::log10(a.sinrSum / a.sinrN) : NAN;
            ues << (u ? "," : "") << "{\"ue\":" << u << ",\"cell_id\":" << cell << ",\"gnb\":" << g
                << ",\"rnti\":" << rrc->GetRnti() << ",\"connected\":" << (connected ? "true" : "false")
                << ",\"sst\":" << UeSst(u) << ",\"rx_packets\":" << a.packets << ",\"thp_mbps\":" << Num(thp)
                << ",\"delay_ms\":" << Num(delay) << ",\"sinr_db\":" << Num(sinrDb, 2) << ",\"rsrp_dbm\":{";
            bool first = true;
            for (const auto& [c, r] : m_lastRsrp[u])
            {
                ues << (first ? "" : ",") << "\"" << c << "\":" << Num(r, 2);
                first = false;
            }
            // RSRQ por célula medida e posição (x, y) do UE: entradas do AD original do O-RAN SC (docs/16 §10.18)
            ues << "},\"rsrq_db\":{";
            first = true;
            for (const auto& [c, q] : m_lastRsrq[u])
            {
                ues << (first ? "" : ",") << "\"" << c << "\":" << Num(q, 2);
                first = false;
            }
            Ptr<MobilityModel> mob = m_ueDevs.Get(u)->GetNode()->GetObject<MobilityModel>();
            Vector pos = mob ? mob->GetPosition() : Vector(NAN, NAN, NAN);
            ues << "},\"pos\":[" << Num(pos.x, 2) << "," << Num(pos.y, 2) << "]";
            // aquecimento (docs/16 §10.24): vazão de subida e rótulo real de degradação, quando ligados
            RdlWarmupRegistry& reg = RdlWarmup();
            uint32_t nodeId = m_ueDevs.Get(u)->GetNode()->GetId();
            auto ul = reg.ulServer.find(nodeId);
            if (ul != reg.ulServer.end())
            {
                uint64_t rx = ul->second->GetReceived();
                double ulMbps = (rx - m_ulPrev[nodeId]) * reg.ulPacketSize * 8.0 / (m_window * 1e6);
                m_ulPrev[nodeId] = rx;
                if (g >= 0 && connected)
                {
                    ulPerGnb[g] += ulMbps;
                }
                ues << ",\"thp_ul_mbps\":" << Num(ulMbps);
            }
            auto deg = reg.degraded.find(nodeId);
            if (deg != reg.degraded.end())
            {
                bool on = false;
                for (const auto& [t0, t1] : deg->second)
                {
                    on = on || (now >= t0 && now < t1);
                }
                ues << ",\"gt_degraded\":" << (on ? "true" : "false");
            }
            ues << "}";
        }
        std::ostringstream o;
        o << "{\"type\":\"kpm\",\"t\":" << Num(now, 3) << ",\"window\":" << Num(m_window, 3) << ",\"cells\":[";
        for (uint32_t g = 0; g < m_gnbDevs.GetN(); ++g)
        {
            Ptr<NrGnbNetDevice> gnb = DynamicCast<NrGnbNetDevice>(m_gnbDevs.Get(g));
            const CellAcc& c = m_cellAcc[g];
            const UeAcc& pg = perGnb[g];
            o << (g ? "," : "") << "{\"gnb\":" << g << ",\"cell_id\":" << CellIdOf(g)
              << ",\"tx_power_dbm\":" << Num(NrHelper::GetGnbPhy(gnb, 0)->GetTxPower(), 2)
              << ",\"sleeping\":" << (m_savedTxPower.count(g) ? "true" : "false")
              << ",\"prb_quota\":" << Num(m_prbQuota.count(g) ? m_prbQuota.at(g) : 100.0, 1)
              << ",\"scheduler_weight\":" << Num(m_schedWeight.count(g) ? m_schedWeight.at(g) : NAN, 1)
              << ",\"a3_offset_db\":" << Num(A3OffsetOf(gnb, g), 1)
              << ",\"prb_util\":" << Num(c.availReg > 0 ? c.usedReg / c.availReg : NAN)
              << ",\"n_ues\":" << nUes[g] << ",\"thp_mbps\":" << Num(pg.bytes * 8.0 / (m_window * 1e6))
              << ",\"delay_ms\":" << Num(pg.packets ? pg.delaySumMs / pg.packets : NAN);
            if (!RdlWarmup().ulServer.empty())
            {
                o << ",\"thp_ul_mbps\":" << Num(ulPerGnb[g]);
            }
            o << "}";
        }
        o << "],\"ues\":[" << ues.str() << "],\"control_outcomes\":[";
        for (size_t i = 0; i < m_outcomes.size(); ++i)
        {
            o << (i ? "," : "") << m_outcomes[i];
        }
        m_outcomes.clear();
        o << "]}";
        return o.str();
    }

    void SendLine(const std::string& s)
    {
        std::string msg = s + "\n";
        size_t off = 0;
        while (off < msg.size())
        {
            ssize_t n = write(m_fd, msg.data() + off, msg.size() - off);
            if (n <= 0)
            {
                NS_FATAL_ERROR("Malha fechada: falha ao escrever no socket: " << std::strerror(errno));
            }
            off += static_cast<size_t>(n);
        }
    }

    std::string ReadLine()
    {
        while (true)
        {
            size_t nl = m_rbuf.find('\n');
            if (nl != std::string::npos)
            {
                std::string line = m_rbuf.substr(0, nl);
                m_rbuf.erase(0, nl + 1);
                return line;
            }
            char buf[4096];
            ssize_t n = read(m_fd, buf, sizeof(buf));
            if (n <= 0)
            {
                NS_FATAL_ERROR("Malha fechada: orquestrador fechou o socket");
            }
            m_rbuf.append(buf, static_cast<size_t>(n));
        }
    }

    void CloseWindow()
    {
        SendLine(KpmJson());
        m_ueAcc.clear();
        m_cellAcc.clear();
        double now = Simulator::Now().GetSeconds();
        m_lastWindowT = now;
        while (true)
        {
            std::string line = ReadLine();
            if (line == "END")
            {
                break;
            }
            std::istringstream in(line);
            std::string tag;
            Action a;
            a.time = now;
            in >> tag >> a.gnb >> a.parameter >> a.value >> a.ue >> a.xapp >> a.id;
            if (tag != "ACT" || in.fail())
            {
                NS_FATAL_ERROR("Malha fechada: linha inválida do orquestrador: " << line);
            }
            Apply(a);
        }
        Simulator::Schedule(Seconds(m_window), &RdlActuation::CloseWindow, this);
    }

    int m_fd{-1};
    double m_window{0.2};
    double m_lastWindowT{0.0};
    std::string m_rbuf;
    std::map<uint32_t, uint32_t> m_ueOfNode;
    std::map<uint32_t, UeAcc> m_ueAcc;
    std::map<uint32_t, std::map<uint16_t, double>> m_lastRsrp;
    std::map<uint32_t, std::map<uint16_t, double>> m_lastRsrq;   // RSRQ (dB) por célula medida
    std::map<uint32_t, CellAcc> m_cellAcc;

    const double kSleepTxPowerDbm = -30.0;
    std::map<uint32_t, double> m_savedTxPower;
    std::map<uint32_t, uint32_t> m_ueSst;            // índice do UE -> SST (SetUeSst)
    std::map<uint32_t, double> m_schedWeight;         // gNB -> SCHEDULER_WEIGHT aplicado
    std::map<uint32_t, double> m_a3Offset;            // gNB -> A3_OFFSET aplicado (dB)
    // ciclo E2 da malha fechada (docs/16 §10.1): resultado de cada controle, devolvido na Indication seguinte
    // (ACK/Failure no orquestrador), e a cota de PRB em vigor por gNB (estado aplicado para o KPM_t1)
    std::vector<std::string> m_outcomes;
    std::map<uint32_t, double> m_prbQuota;
    std::map<uint32_t, uint64_t> m_ulPrev; // pacotes de subida já contados por nó de UE (docs/16 §10.24)
    const Time kHandoverSpacing = MilliSeconds(10);
    // Handover pendente por UE (docs/16 §10.20): até o HandoverEndOk/EndError do UE, ou este prazo
    const Time kHandoverPendingTimeout = Seconds(2);
    std::map<uint32_t, Time> m_hoPending;
    std::set<uint32_t> m_hoTraced;
    Ptr<NrHelper> m_nrHelper;
    NetDeviceContainer m_gnbDevs;
    NetDeviceContainer m_ueDevs;
    std::ofstream m_log;
};

// ---------------------------------------------------------------------------------------
// Série temporal de KPIs por célula
// ---------------------------------------------------------------------------------------

class RdlKpiSampler
{
  public:
    RdlKpiSampler(NetDeviceContainer ueDevs, double periodS, double simTime)
        : m_period(periodS),
          m_simTime(simTime)
    {
        for (uint32_t u = 0; u < ueDevs.GetN(); ++u)
        {
            m_ueByNode[ueDevs.Get(u)->GetNode()->GetId()] = DynamicCast<NrUeNetDevice>(ueDevs.Get(u));
        }
        m_out.open("rdl_kpi_timeseries.csv");
        m_out << "t_end_s,cell_id,rx_packets,rx_bytes,throughput_mbps,mean_delay_ms\n";
        // ns-3.48: UdpServer herda de SinkApplication; o trace sem endereço dispara antes
        // de o SeqTsHeader ser removido, o que permite medir o atraso fim a fim.
        Config::Connect("/NodeList/*/ApplicationList/*/$ns3::UdpServer/RxWithoutAddress",
                        MakeCallback(&RdlKpiSampler::OnRx, this));
        Simulator::Schedule(Seconds(m_period), &RdlKpiSampler::Flush, this);
    }

  private:
    struct Acc
    {
        uint64_t packets{0};
        uint64_t bytes{0};
        double delaySumMs{0.0};
    };

    void OnRx(std::string context, Ptr<const Packet> packet)
    {
        uint32_t nodeId = std::stoul(context.substr(10, context.find('/', 10) - 10)); // "/NodeList/<id>/"
        auto it = m_ueByNode.find(nodeId);
        uint16_t cell = it != m_ueByNode.end() ? it->second->GetRrc()->GetCellId() : 0;
        Acc& acc = m_window[cell];
        acc.packets++;
        acc.bytes += packet->GetSize();
        SeqTsHeader seqTs;
        Ptr<Packet> copy = packet->Copy();
        if (copy->GetSize() >= seqTs.GetSerializedSize() && copy->PeekHeader(seqTs))
        {
            acc.delaySumMs += (Simulator::Now() - seqTs.GetTs()).GetSeconds() * 1000.0;
        }
    }

    void Flush()
    {
        double now = Simulator::Now().GetSeconds();
        double totalMbps = 0.0;
        double delaySum = 0.0;
        uint64_t packets = 0;
        for (const auto& [cell, acc] : m_window)
        {
            double mbps = acc.bytes * 8.0 / (m_period * 1e6);
            double delay = acc.packets ? acc.delaySumMs / acc.packets : 0.0;
            m_out << std::fixed << std::setprecision(3) << now << "," << cell << "," << acc.packets << ","
                  << acc.bytes << "," << mbps << "," << delay << "\n";
            totalMbps += mbps;
            delaySum += acc.delaySumMs;
            packets += acc.packets;
        }
        m_out.flush();
        if (std::fmod(now + 1e-9, 1.0) < m_period - 1e-9)
        {
            std::cout << "[RDL-KPI] t=" << std::fixed << std::setprecision(1) << now
                      << "s vazao=" << std::setprecision(2) << totalMbps << " Mbps atraso="
                      << (packets ? delaySum / packets : 0.0) << " ms" << std::endl;
        }
        m_window.clear();
        if (now + m_period <= m_simTime + 1e-9)
        {
            Simulator::Schedule(Seconds(m_period), &RdlKpiSampler::Flush, this);
        }
    }

    double m_period;
    double m_simTime;
    std::map<uint32_t, Ptr<NrUeNetDevice>> m_ueByNode;
    std::map<uint16_t, Acc> m_window;
    std::ofstream m_out;
};

} // namespace ns3

#endif // RDL_NR_COMMON_H
