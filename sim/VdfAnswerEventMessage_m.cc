//
// Generated file, do not edit! Created by opp_msgtool 6.0 from VdfAnswerEventMessage.msg.
//

// Disable warnings about unused variables, empty switch stmts, etc:
#ifdef _MSC_VER
#  pragma warning(disable:4101)
#  pragma warning(disable:4065)
#endif

#if defined(__clang__)
#  pragma clang diagnostic ignored "-Wshadow"
#  pragma clang diagnostic ignored "-Wconversion"
#  pragma clang diagnostic ignored "-Wunused-parameter"
#  pragma clang diagnostic ignored "-Wc++98-compat"
#  pragma clang diagnostic ignored "-Wunreachable-code-break"
#  pragma clang diagnostic ignored "-Wold-style-cast"
#elif defined(__GNUC__)
#  pragma GCC diagnostic ignored "-Wshadow"
#  pragma GCC diagnostic ignored "-Wconversion"
#  pragma GCC diagnostic ignored "-Wunused-parameter"
#  pragma GCC diagnostic ignored "-Wold-style-cast"
#  pragma GCC diagnostic ignored "-Wsuggest-attribute=noreturn"
#  pragma GCC diagnostic ignored "-Wfloat-conversion"
#endif

#include <iostream>
#include <sstream>
#include <memory>
#include <type_traits>
#include "VdfAnswerEventMessage_m.h"

namespace omnetpp {

// Template pack/unpack rules. They are declared *after* a1l type-specific pack functions for multiple reasons.
// They are in the omnetpp namespace, to allow them to be found by argument-dependent lookup via the cCommBuffer argument

// Packing/unpacking an std::vector
template<typename T, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::vector<T,A>& v)
{
    int n = v.size();
    doParsimPacking(buffer, n);
    for (int i = 0; i < n; i++)
        doParsimPacking(buffer, v[i]);
}

template<typename T, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::vector<T,A>& v)
{
    int n;
    doParsimUnpacking(buffer, n);
    v.resize(n);
    for (int i = 0; i < n; i++)
        doParsimUnpacking(buffer, v[i]);
}

// Packing/unpacking an std::list
template<typename T, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::list<T,A>& l)
{
    doParsimPacking(buffer, (int)l.size());
    for (typename std::list<T,A>::const_iterator it = l.begin(); it != l.end(); ++it)
        doParsimPacking(buffer, (T&)*it);
}

template<typename T, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::list<T,A>& l)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        l.push_back(T());
        doParsimUnpacking(buffer, l.back());
    }
}

// Packing/unpacking an std::set
template<typename T, typename Tr, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::set<T,Tr,A>& s)
{
    doParsimPacking(buffer, (int)s.size());
    for (typename std::set<T,Tr,A>::const_iterator it = s.begin(); it != s.end(); ++it)
        doParsimPacking(buffer, *it);
}

template<typename T, typename Tr, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::set<T,Tr,A>& s)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        T x;
        doParsimUnpacking(buffer, x);
        s.insert(x);
    }
}

// Packing/unpacking an std::map
template<typename K, typename V, typename Tr, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::map<K,V,Tr,A>& m)
{
    doParsimPacking(buffer, (int)m.size());
    for (typename std::map<K,V,Tr,A>::const_iterator it = m.begin(); it != m.end(); ++it) {
        doParsimPacking(buffer, it->first);
        doParsimPacking(buffer, it->second);
    }
}

template<typename K, typename V, typename Tr, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::map<K,V,Tr,A>& m)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        K k; V v;
        doParsimUnpacking(buffer, k);
        doParsimUnpacking(buffer, v);
        m[k] = v;
    }
}

// Default pack/unpack function for arrays
template<typename T>
void doParsimArrayPacking(omnetpp::cCommBuffer *b, const T *t, int n)
{
    for (int i = 0; i < n; i++)
        doParsimPacking(b, t[i]);
}

template<typename T>
void doParsimArrayUnpacking(omnetpp::cCommBuffer *b, T *t, int n)
{
    for (int i = 0; i < n; i++)
        doParsimUnpacking(b, t[i]);
}

// Default rule to prevent compiler from choosing base class' doParsimPacking() function
template<typename T>
void doParsimPacking(omnetpp::cCommBuffer *, const T& t)
{
    throw omnetpp::cRuntimeError("Parsim error: No doParsimPacking() function for type %s", omnetpp::opp_typename(typeid(t)));
}

template<typename T>
void doParsimUnpacking(omnetpp::cCommBuffer *, T& t)
{
    throw omnetpp::cRuntimeError("Parsim error: No doParsimUnpacking() function for type %s", omnetpp::opp_typename(typeid(t)));
}

}  // namespace omnetpp

namespace vanet_c1c2 {

Register_Class(VdfAnswerEventMessage)

VdfAnswerEventMessage::VdfAnswerEventMessage(const char *name, short kind) : ::omnetpp::cPacket(name, kind)
{
}

VdfAnswerEventMessage::VdfAnswerEventMessage(const VdfAnswerEventMessage& other) : ::omnetpp::cPacket(other)
{
    copy(other);
}

VdfAnswerEventMessage::~VdfAnswerEventMessage()
{
}

VdfAnswerEventMessage& VdfAnswerEventMessage::operator=(const VdfAnswerEventMessage& other)
{
    if (this == &other) return *this;
    ::omnetpp::cPacket::operator=(other);
    copy(other);
    return *this;
}

void VdfAnswerEventMessage::copy(const VdfAnswerEventMessage& other)
{
    this->puzzleId = other.puzzleId;
    this->rsuId = other.rsuId;
    this->rsuMacAddress = other.rsuMacAddress;
    this->identityId = other.identityId;
    this->physId = other.physId;
    this->sendTime = other.sendTime;
    this->difficultyT = other.difficultyT;
    this->computeTimeC = other.computeTimeC;
    this->kConc = other.kConc;
    this->kappa = other.kappa;
    this->loadFactorU = other.loadFactorU;
    this->deviceClass = other.deviceClass;
    this->trueSpeedFactor = other.trueSpeedFactor;
    this->claimedX = other.claimedX;
    this->claimedY = other.claimedY;
    this->posTime = other.posTime;
    this->distToRsu = other.distToRsu;
    this->rssiDbm = other.rssiDbm;
    this->rsuReceptionTime = other.rsuReceptionTime;
    this->isCalibration_ = other.isCalibration_;
    this->calibSeq = other.calibSeq;
}

void VdfAnswerEventMessage::parsimPack(omnetpp::cCommBuffer *b) const
{
    ::omnetpp::cPacket::parsimPack(b);
    doParsimPacking(b,this->puzzleId);
    doParsimPacking(b,this->rsuId);
    doParsimPacking(b,this->rsuMacAddress);
    doParsimPacking(b,this->identityId);
    doParsimPacking(b,this->physId);
    doParsimPacking(b,this->sendTime);
    doParsimPacking(b,this->difficultyT);
    doParsimPacking(b,this->computeTimeC);
    doParsimPacking(b,this->kConc);
    doParsimPacking(b,this->kappa);
    doParsimPacking(b,this->loadFactorU);
    doParsimPacking(b,this->deviceClass);
    doParsimPacking(b,this->trueSpeedFactor);
    doParsimPacking(b,this->claimedX);
    doParsimPacking(b,this->claimedY);
    doParsimPacking(b,this->posTime);
    doParsimPacking(b,this->distToRsu);
    doParsimPacking(b,this->rssiDbm);
    doParsimPacking(b,this->rsuReceptionTime);
    doParsimPacking(b,this->isCalibration_);
    doParsimPacking(b,this->calibSeq);
}

void VdfAnswerEventMessage::parsimUnpack(omnetpp::cCommBuffer *b)
{
    ::omnetpp::cPacket::parsimUnpack(b);
    doParsimUnpacking(b,this->puzzleId);
    doParsimUnpacking(b,this->rsuId);
    doParsimUnpacking(b,this->rsuMacAddress);
    doParsimUnpacking(b,this->identityId);
    doParsimUnpacking(b,this->physId);
    doParsimUnpacking(b,this->sendTime);
    doParsimUnpacking(b,this->difficultyT);
    doParsimUnpacking(b,this->computeTimeC);
    doParsimUnpacking(b,this->kConc);
    doParsimUnpacking(b,this->kappa);
    doParsimUnpacking(b,this->loadFactorU);
    doParsimUnpacking(b,this->deviceClass);
    doParsimUnpacking(b,this->trueSpeedFactor);
    doParsimUnpacking(b,this->claimedX);
    doParsimUnpacking(b,this->claimedY);
    doParsimUnpacking(b,this->posTime);
    doParsimUnpacking(b,this->distToRsu);
    doParsimUnpacking(b,this->rssiDbm);
    doParsimUnpacking(b,this->rsuReceptionTime);
    doParsimUnpacking(b,this->isCalibration_);
    doParsimUnpacking(b,this->calibSeq);
}

int VdfAnswerEventMessage::getPuzzleId() const
{
    return this->puzzleId;
}

void VdfAnswerEventMessage::setPuzzleId(int puzzleId)
{
    this->puzzleId = puzzleId;
}

int VdfAnswerEventMessage::getRsuId() const
{
    return this->rsuId;
}

void VdfAnswerEventMessage::setRsuId(int rsuId)
{
    this->rsuId = rsuId;
}

long VdfAnswerEventMessage::getRsuMacAddress() const
{
    return this->rsuMacAddress;
}

void VdfAnswerEventMessage::setRsuMacAddress(long rsuMacAddress)
{
    this->rsuMacAddress = rsuMacAddress;
}

const char * VdfAnswerEventMessage::getIdentityId() const
{
    return this->identityId.c_str();
}

void VdfAnswerEventMessage::setIdentityId(const char * identityId)
{
    this->identityId = identityId;
}

const char * VdfAnswerEventMessage::getPhysId() const
{
    return this->physId.c_str();
}

void VdfAnswerEventMessage::setPhysId(const char * physId)
{
    this->physId = physId;
}

::omnetpp::simtime_t VdfAnswerEventMessage::getSendTime() const
{
    return this->sendTime;
}

void VdfAnswerEventMessage::setSendTime(::omnetpp::simtime_t sendTime)
{
    this->sendTime = sendTime;
}

int VdfAnswerEventMessage::getDifficultyT() const
{
    return this->difficultyT;
}

void VdfAnswerEventMessage::setDifficultyT(int difficultyT)
{
    this->difficultyT = difficultyT;
}

double VdfAnswerEventMessage::getComputeTimeC() const
{
    return this->computeTimeC;
}

void VdfAnswerEventMessage::setComputeTimeC(double computeTimeC)
{
    this->computeTimeC = computeTimeC;
}

int VdfAnswerEventMessage::getKConc() const
{
    return this->kConc;
}

void VdfAnswerEventMessage::setKConc(int kConc)
{
    this->kConc = kConc;
}

double VdfAnswerEventMessage::getKappa() const
{
    return this->kappa;
}

void VdfAnswerEventMessage::setKappa(double kappa)
{
    this->kappa = kappa;
}

double VdfAnswerEventMessage::getLoadFactorU() const
{
    return this->loadFactorU;
}

void VdfAnswerEventMessage::setLoadFactorU(double loadFactorU)
{
    this->loadFactorU = loadFactorU;
}

const char * VdfAnswerEventMessage::getDeviceClass() const
{
    return this->deviceClass.c_str();
}

void VdfAnswerEventMessage::setDeviceClass(const char * deviceClass)
{
    this->deviceClass = deviceClass;
}

double VdfAnswerEventMessage::getTrueSpeedFactor() const
{
    return this->trueSpeedFactor;
}

void VdfAnswerEventMessage::setTrueSpeedFactor(double trueSpeedFactor)
{
    this->trueSpeedFactor = trueSpeedFactor;
}

double VdfAnswerEventMessage::getClaimedX() const
{
    return this->claimedX;
}

void VdfAnswerEventMessage::setClaimedX(double claimedX)
{
    this->claimedX = claimedX;
}

double VdfAnswerEventMessage::getClaimedY() const
{
    return this->claimedY;
}

void VdfAnswerEventMessage::setClaimedY(double claimedY)
{
    this->claimedY = claimedY;
}

double VdfAnswerEventMessage::getPosTime() const
{
    return this->posTime;
}

void VdfAnswerEventMessage::setPosTime(double posTime)
{
    this->posTime = posTime;
}

double VdfAnswerEventMessage::getDistToRsu() const
{
    return this->distToRsu;
}

void VdfAnswerEventMessage::setDistToRsu(double distToRsu)
{
    this->distToRsu = distToRsu;
}

double VdfAnswerEventMessage::getRssiDbm() const
{
    return this->rssiDbm;
}

void VdfAnswerEventMessage::setRssiDbm(double rssiDbm)
{
    this->rssiDbm = rssiDbm;
}

::omnetpp::simtime_t VdfAnswerEventMessage::getRsuReceptionTime() const
{
    return this->rsuReceptionTime;
}

void VdfAnswerEventMessage::setRsuReceptionTime(::omnetpp::simtime_t rsuReceptionTime)
{
    this->rsuReceptionTime = rsuReceptionTime;
}

bool VdfAnswerEventMessage::isCalibration() const
{
    return this->isCalibration_;
}

void VdfAnswerEventMessage::setIsCalibration(bool isCalibration)
{
    this->isCalibration_ = isCalibration;
}

int VdfAnswerEventMessage::getCalibSeq() const
{
    return this->calibSeq;
}

void VdfAnswerEventMessage::setCalibSeq(int calibSeq)
{
    this->calibSeq = calibSeq;
}

class VdfAnswerEventMessageDescriptor : public omnetpp::cClassDescriptor
{
  private:
    mutable const char **propertyNames;
    enum FieldConstants {
        FIELD_puzzleId,
        FIELD_rsuId,
        FIELD_rsuMacAddress,
        FIELD_identityId,
        FIELD_physId,
        FIELD_sendTime,
        FIELD_difficultyT,
        FIELD_computeTimeC,
        FIELD_kConc,
        FIELD_kappa,
        FIELD_loadFactorU,
        FIELD_deviceClass,
        FIELD_trueSpeedFactor,
        FIELD_claimedX,
        FIELD_claimedY,
        FIELD_posTime,
        FIELD_distToRsu,
        FIELD_rssiDbm,
        FIELD_rsuReceptionTime,
        FIELD_isCalibration,
        FIELD_calibSeq,
    };
  public:
    VdfAnswerEventMessageDescriptor();
    virtual ~VdfAnswerEventMessageDescriptor();

    virtual bool doesSupport(omnetpp::cObject *obj) const override;
    virtual const char **getPropertyNames() const override;
    virtual const char *getProperty(const char *propertyName) const override;
    virtual int getFieldCount() const override;
    virtual const char *getFieldName(int field) const override;
    virtual int findField(const char *fieldName) const override;
    virtual unsigned int getFieldTypeFlags(int field) const override;
    virtual const char *getFieldTypeString(int field) const override;
    virtual const char **getFieldPropertyNames(int field) const override;
    virtual const char *getFieldProperty(int field, const char *propertyName) const override;
    virtual int getFieldArraySize(omnetpp::any_ptr object, int field) const override;
    virtual void setFieldArraySize(omnetpp::any_ptr object, int field, int size) const override;

    virtual const char *getFieldDynamicTypeString(omnetpp::any_ptr object, int field, int i) const override;
    virtual std::string getFieldValueAsString(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldValueAsString(omnetpp::any_ptr object, int field, int i, const char *value) const override;
    virtual omnetpp::cValue getFieldValue(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldValue(omnetpp::any_ptr object, int field, int i, const omnetpp::cValue& value) const override;

    virtual const char *getFieldStructName(int field) const override;
    virtual omnetpp::any_ptr getFieldStructValuePointer(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldStructValuePointer(omnetpp::any_ptr object, int field, int i, omnetpp::any_ptr ptr) const override;
};

Register_ClassDescriptor(VdfAnswerEventMessageDescriptor)

VdfAnswerEventMessageDescriptor::VdfAnswerEventMessageDescriptor() : omnetpp::cClassDescriptor(omnetpp::opp_typename(typeid(vanet_c1c2::VdfAnswerEventMessage)), "omnetpp::cPacket")
{
    propertyNames = nullptr;
}

VdfAnswerEventMessageDescriptor::~VdfAnswerEventMessageDescriptor()
{
    delete[] propertyNames;
}

bool VdfAnswerEventMessageDescriptor::doesSupport(omnetpp::cObject *obj) const
{
    return dynamic_cast<VdfAnswerEventMessage *>(obj)!=nullptr;
}

const char **VdfAnswerEventMessageDescriptor::getPropertyNames() const
{
    if (!propertyNames) {
        static const char *names[] = {  nullptr };
        omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
        const char **baseNames = base ? base->getPropertyNames() : nullptr;
        propertyNames = mergeLists(baseNames, names);
    }
    return propertyNames;
}

const char *VdfAnswerEventMessageDescriptor::getProperty(const char *propertyName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? base->getProperty(propertyName) : nullptr;
}

int VdfAnswerEventMessageDescriptor::getFieldCount() const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? 21+base->getFieldCount() : 21;
}

unsigned int VdfAnswerEventMessageDescriptor::getFieldTypeFlags(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldTypeFlags(field);
        field -= base->getFieldCount();
    }
    static unsigned int fieldTypeFlags[] = {
        FD_ISEDITABLE,    // FIELD_puzzleId
        FD_ISEDITABLE,    // FIELD_rsuId
        FD_ISEDITABLE,    // FIELD_rsuMacAddress
        FD_ISEDITABLE,    // FIELD_identityId
        FD_ISEDITABLE,    // FIELD_physId
        FD_ISEDITABLE,    // FIELD_sendTime
        FD_ISEDITABLE,    // FIELD_difficultyT
        FD_ISEDITABLE,    // FIELD_computeTimeC
        FD_ISEDITABLE,    // FIELD_kConc
        FD_ISEDITABLE,    // FIELD_kappa
        FD_ISEDITABLE,    // FIELD_loadFactorU
        FD_ISEDITABLE,    // FIELD_deviceClass
        FD_ISEDITABLE,    // FIELD_trueSpeedFactor
        FD_ISEDITABLE,    // FIELD_claimedX
        FD_ISEDITABLE,    // FIELD_claimedY
        FD_ISEDITABLE,    // FIELD_posTime
        FD_ISEDITABLE,    // FIELD_distToRsu
        FD_ISEDITABLE,    // FIELD_rssiDbm
        FD_ISEDITABLE,    // FIELD_rsuReceptionTime
        FD_ISEDITABLE,    // FIELD_isCalibration
        FD_ISEDITABLE,    // FIELD_calibSeq
    };
    return (field >= 0 && field < 21) ? fieldTypeFlags[field] : 0;
}

const char *VdfAnswerEventMessageDescriptor::getFieldName(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldName(field);
        field -= base->getFieldCount();
    }
    static const char *fieldNames[] = {
        "puzzleId",
        "rsuId",
        "rsuMacAddress",
        "identityId",
        "physId",
        "sendTime",
        "difficultyT",
        "computeTimeC",
        "kConc",
        "kappa",
        "loadFactorU",
        "deviceClass",
        "trueSpeedFactor",
        "claimedX",
        "claimedY",
        "posTime",
        "distToRsu",
        "rssiDbm",
        "rsuReceptionTime",
        "isCalibration",
        "calibSeq",
    };
    return (field >= 0 && field < 21) ? fieldNames[field] : nullptr;
}

int VdfAnswerEventMessageDescriptor::findField(const char *fieldName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    int baseIndex = base ? base->getFieldCount() : 0;
    if (strcmp(fieldName, "puzzleId") == 0) return baseIndex + 0;
    if (strcmp(fieldName, "rsuId") == 0) return baseIndex + 1;
    if (strcmp(fieldName, "rsuMacAddress") == 0) return baseIndex + 2;
    if (strcmp(fieldName, "identityId") == 0) return baseIndex + 3;
    if (strcmp(fieldName, "physId") == 0) return baseIndex + 4;
    if (strcmp(fieldName, "sendTime") == 0) return baseIndex + 5;
    if (strcmp(fieldName, "difficultyT") == 0) return baseIndex + 6;
    if (strcmp(fieldName, "computeTimeC") == 0) return baseIndex + 7;
    if (strcmp(fieldName, "kConc") == 0) return baseIndex + 8;
    if (strcmp(fieldName, "kappa") == 0) return baseIndex + 9;
    if (strcmp(fieldName, "loadFactorU") == 0) return baseIndex + 10;
    if (strcmp(fieldName, "deviceClass") == 0) return baseIndex + 11;
    if (strcmp(fieldName, "trueSpeedFactor") == 0) return baseIndex + 12;
    if (strcmp(fieldName, "claimedX") == 0) return baseIndex + 13;
    if (strcmp(fieldName, "claimedY") == 0) return baseIndex + 14;
    if (strcmp(fieldName, "posTime") == 0) return baseIndex + 15;
    if (strcmp(fieldName, "distToRsu") == 0) return baseIndex + 16;
    if (strcmp(fieldName, "rssiDbm") == 0) return baseIndex + 17;
    if (strcmp(fieldName, "rsuReceptionTime") == 0) return baseIndex + 18;
    if (strcmp(fieldName, "isCalibration") == 0) return baseIndex + 19;
    if (strcmp(fieldName, "calibSeq") == 0) return baseIndex + 20;
    return base ? base->findField(fieldName) : -1;
}

const char *VdfAnswerEventMessageDescriptor::getFieldTypeString(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldTypeString(field);
        field -= base->getFieldCount();
    }
    static const char *fieldTypeStrings[] = {
        "int",    // FIELD_puzzleId
        "int",    // FIELD_rsuId
        "long",    // FIELD_rsuMacAddress
        "string",    // FIELD_identityId
        "string",    // FIELD_physId
        "omnetpp::simtime_t",    // FIELD_sendTime
        "int",    // FIELD_difficultyT
        "double",    // FIELD_computeTimeC
        "int",    // FIELD_kConc
        "double",    // FIELD_kappa
        "double",    // FIELD_loadFactorU
        "string",    // FIELD_deviceClass
        "double",    // FIELD_trueSpeedFactor
        "double",    // FIELD_claimedX
        "double",    // FIELD_claimedY
        "double",    // FIELD_posTime
        "double",    // FIELD_distToRsu
        "double",    // FIELD_rssiDbm
        "omnetpp::simtime_t",    // FIELD_rsuReceptionTime
        "bool",    // FIELD_isCalibration
        "int",    // FIELD_calibSeq
    };
    return (field >= 0 && field < 21) ? fieldTypeStrings[field] : nullptr;
}

const char **VdfAnswerEventMessageDescriptor::getFieldPropertyNames(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldPropertyNames(field);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    }
}

const char *VdfAnswerEventMessageDescriptor::getFieldProperty(int field, const char *propertyName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldProperty(field, propertyName);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    }
}

int VdfAnswerEventMessageDescriptor::getFieldArraySize(omnetpp::any_ptr object, int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldArraySize(object, field);
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        default: return 0;
    }
}

void VdfAnswerEventMessageDescriptor::setFieldArraySize(omnetpp::any_ptr object, int field, int size) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldArraySize(object, field, size);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set array size of field %d of class 'VdfAnswerEventMessage'", field);
    }
}

const char *VdfAnswerEventMessageDescriptor::getFieldDynamicTypeString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldDynamicTypeString(object,field,i);
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        default: return nullptr;
    }
}

std::string VdfAnswerEventMessageDescriptor::getFieldValueAsString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValueAsString(object,field,i);
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: return long2string(pp->getPuzzleId());
        case FIELD_rsuId: return long2string(pp->getRsuId());
        case FIELD_rsuMacAddress: return long2string(pp->getRsuMacAddress());
        case FIELD_identityId: return oppstring2string(pp->getIdentityId());
        case FIELD_physId: return oppstring2string(pp->getPhysId());
        case FIELD_sendTime: return simtime2string(pp->getSendTime());
        case FIELD_difficultyT: return long2string(pp->getDifficultyT());
        case FIELD_computeTimeC: return double2string(pp->getComputeTimeC());
        case FIELD_kConc: return long2string(pp->getKConc());
        case FIELD_kappa: return double2string(pp->getKappa());
        case FIELD_loadFactorU: return double2string(pp->getLoadFactorU());
        case FIELD_deviceClass: return oppstring2string(pp->getDeviceClass());
        case FIELD_trueSpeedFactor: return double2string(pp->getTrueSpeedFactor());
        case FIELD_claimedX: return double2string(pp->getClaimedX());
        case FIELD_claimedY: return double2string(pp->getClaimedY());
        case FIELD_posTime: return double2string(pp->getPosTime());
        case FIELD_distToRsu: return double2string(pp->getDistToRsu());
        case FIELD_rssiDbm: return double2string(pp->getRssiDbm());
        case FIELD_rsuReceptionTime: return simtime2string(pp->getRsuReceptionTime());
        case FIELD_isCalibration: return bool2string(pp->isCalibration());
        case FIELD_calibSeq: return long2string(pp->getCalibSeq());
        default: return "";
    }
}

void VdfAnswerEventMessageDescriptor::setFieldValueAsString(omnetpp::any_ptr object, int field, int i, const char *value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValueAsString(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: pp->setPuzzleId(string2long(value)); break;
        case FIELD_rsuId: pp->setRsuId(string2long(value)); break;
        case FIELD_rsuMacAddress: pp->setRsuMacAddress(string2long(value)); break;
        case FIELD_identityId: pp->setIdentityId((value)); break;
        case FIELD_physId: pp->setPhysId((value)); break;
        case FIELD_sendTime: pp->setSendTime(string2simtime(value)); break;
        case FIELD_difficultyT: pp->setDifficultyT(string2long(value)); break;
        case FIELD_computeTimeC: pp->setComputeTimeC(string2double(value)); break;
        case FIELD_kConc: pp->setKConc(string2long(value)); break;
        case FIELD_kappa: pp->setKappa(string2double(value)); break;
        case FIELD_loadFactorU: pp->setLoadFactorU(string2double(value)); break;
        case FIELD_deviceClass: pp->setDeviceClass((value)); break;
        case FIELD_trueSpeedFactor: pp->setTrueSpeedFactor(string2double(value)); break;
        case FIELD_claimedX: pp->setClaimedX(string2double(value)); break;
        case FIELD_claimedY: pp->setClaimedY(string2double(value)); break;
        case FIELD_posTime: pp->setPosTime(string2double(value)); break;
        case FIELD_distToRsu: pp->setDistToRsu(string2double(value)); break;
        case FIELD_rssiDbm: pp->setRssiDbm(string2double(value)); break;
        case FIELD_rsuReceptionTime: pp->setRsuReceptionTime(string2simtime(value)); break;
        case FIELD_isCalibration: pp->setIsCalibration(string2bool(value)); break;
        case FIELD_calibSeq: pp->setCalibSeq(string2long(value)); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfAnswerEventMessage'", field);
    }
}

omnetpp::cValue VdfAnswerEventMessageDescriptor::getFieldValue(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValue(object,field,i);
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: return pp->getPuzzleId();
        case FIELD_rsuId: return pp->getRsuId();
        case FIELD_rsuMacAddress: return (omnetpp::intval_t)(pp->getRsuMacAddress());
        case FIELD_identityId: return pp->getIdentityId();
        case FIELD_physId: return pp->getPhysId();
        case FIELD_sendTime: return pp->getSendTime().dbl();
        case FIELD_difficultyT: return pp->getDifficultyT();
        case FIELD_computeTimeC: return pp->getComputeTimeC();
        case FIELD_kConc: return pp->getKConc();
        case FIELD_kappa: return pp->getKappa();
        case FIELD_loadFactorU: return pp->getLoadFactorU();
        case FIELD_deviceClass: return pp->getDeviceClass();
        case FIELD_trueSpeedFactor: return pp->getTrueSpeedFactor();
        case FIELD_claimedX: return pp->getClaimedX();
        case FIELD_claimedY: return pp->getClaimedY();
        case FIELD_posTime: return pp->getPosTime();
        case FIELD_distToRsu: return pp->getDistToRsu();
        case FIELD_rssiDbm: return pp->getRssiDbm();
        case FIELD_rsuReceptionTime: return pp->getRsuReceptionTime().dbl();
        case FIELD_isCalibration: return pp->isCalibration();
        case FIELD_calibSeq: return pp->getCalibSeq();
        default: throw omnetpp::cRuntimeError("Cannot return field %d of class 'VdfAnswerEventMessage' as cValue -- field index out of range?", field);
    }
}

void VdfAnswerEventMessageDescriptor::setFieldValue(omnetpp::any_ptr object, int field, int i, const omnetpp::cValue& value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValue(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: pp->setPuzzleId(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_rsuId: pp->setRsuId(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_rsuMacAddress: pp->setRsuMacAddress(omnetpp::checked_int_cast<long>(value.intValue())); break;
        case FIELD_identityId: pp->setIdentityId(value.stringValue()); break;
        case FIELD_physId: pp->setPhysId(value.stringValue()); break;
        case FIELD_sendTime: pp->setSendTime(value.doubleValue()); break;
        case FIELD_difficultyT: pp->setDifficultyT(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_computeTimeC: pp->setComputeTimeC(value.doubleValue()); break;
        case FIELD_kConc: pp->setKConc(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_kappa: pp->setKappa(value.doubleValue()); break;
        case FIELD_loadFactorU: pp->setLoadFactorU(value.doubleValue()); break;
        case FIELD_deviceClass: pp->setDeviceClass(value.stringValue()); break;
        case FIELD_trueSpeedFactor: pp->setTrueSpeedFactor(value.doubleValue()); break;
        case FIELD_claimedX: pp->setClaimedX(value.doubleValue()); break;
        case FIELD_claimedY: pp->setClaimedY(value.doubleValue()); break;
        case FIELD_posTime: pp->setPosTime(value.doubleValue()); break;
        case FIELD_distToRsu: pp->setDistToRsu(value.doubleValue()); break;
        case FIELD_rssiDbm: pp->setRssiDbm(value.doubleValue()); break;
        case FIELD_rsuReceptionTime: pp->setRsuReceptionTime(value.doubleValue()); break;
        case FIELD_isCalibration: pp->setIsCalibration(value.boolValue()); break;
        case FIELD_calibSeq: pp->setCalibSeq(omnetpp::checked_int_cast<int>(value.intValue())); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfAnswerEventMessage'", field);
    }
}

const char *VdfAnswerEventMessageDescriptor::getFieldStructName(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldStructName(field);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    };
}

omnetpp::any_ptr VdfAnswerEventMessageDescriptor::getFieldStructValuePointer(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldStructValuePointer(object, field, i);
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        default: return omnetpp::any_ptr(nullptr);
    }
}

void VdfAnswerEventMessageDescriptor::setFieldStructValuePointer(omnetpp::any_ptr object, int field, int i, omnetpp::any_ptr ptr) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldStructValuePointer(object, field, i, ptr);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerEventMessage *pp = omnetpp::fromAnyPtr<VdfAnswerEventMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfAnswerEventMessage'", field);
    }
}

}  // namespace vanet_c1c2

namespace omnetpp {

}  // namespace omnetpp

