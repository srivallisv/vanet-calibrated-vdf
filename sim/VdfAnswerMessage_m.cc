//
// Generated file, do not edit! Created by opp_msgtool 6.0 from VdfAnswerMessage.msg.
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
#include "VdfAnswerMessage_m.h"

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

Register_Class(VdfAnswerMessage)

VdfAnswerMessage::VdfAnswerMessage(const char *name, short kind) : ::omnetpp::cPacket(name, kind)
{
}

VdfAnswerMessage::VdfAnswerMessage(const VdfAnswerMessage& other) : ::omnetpp::cPacket(other)
{
    copy(other);
}

VdfAnswerMessage::~VdfAnswerMessage()
{
}

VdfAnswerMessage& VdfAnswerMessage::operator=(const VdfAnswerMessage& other)
{
    if (this == &other) return *this;
    ::omnetpp::cPacket::operator=(other);
    copy(other);
    return *this;
}

void VdfAnswerMessage::copy(const VdfAnswerMessage& other)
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
    this->isCalibration_ = other.isCalibration_;
    this->calibSeq = other.calibSeq;
}

void VdfAnswerMessage::parsimPack(omnetpp::cCommBuffer *b) const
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
    doParsimPacking(b,this->isCalibration_);
    doParsimPacking(b,this->calibSeq);
}

void VdfAnswerMessage::parsimUnpack(omnetpp::cCommBuffer *b)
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
    doParsimUnpacking(b,this->isCalibration_);
    doParsimUnpacking(b,this->calibSeq);
}

int VdfAnswerMessage::getPuzzleId() const
{
    return this->puzzleId;
}

void VdfAnswerMessage::setPuzzleId(int puzzleId)
{
    this->puzzleId = puzzleId;
}

int VdfAnswerMessage::getRsuId() const
{
    return this->rsuId;
}

void VdfAnswerMessage::setRsuId(int rsuId)
{
    this->rsuId = rsuId;
}

long VdfAnswerMessage::getRsuMacAddress() const
{
    return this->rsuMacAddress;
}

void VdfAnswerMessage::setRsuMacAddress(long rsuMacAddress)
{
    this->rsuMacAddress = rsuMacAddress;
}

const char * VdfAnswerMessage::getIdentityId() const
{
    return this->identityId.c_str();
}

void VdfAnswerMessage::setIdentityId(const char * identityId)
{
    this->identityId = identityId;
}

const char * VdfAnswerMessage::getPhysId() const
{
    return this->physId.c_str();
}

void VdfAnswerMessage::setPhysId(const char * physId)
{
    this->physId = physId;
}

::omnetpp::simtime_t VdfAnswerMessage::getSendTime() const
{
    return this->sendTime;
}

void VdfAnswerMessage::setSendTime(::omnetpp::simtime_t sendTime)
{
    this->sendTime = sendTime;
}

int VdfAnswerMessage::getDifficultyT() const
{
    return this->difficultyT;
}

void VdfAnswerMessage::setDifficultyT(int difficultyT)
{
    this->difficultyT = difficultyT;
}

double VdfAnswerMessage::getComputeTimeC() const
{
    return this->computeTimeC;
}

void VdfAnswerMessage::setComputeTimeC(double computeTimeC)
{
    this->computeTimeC = computeTimeC;
}

int VdfAnswerMessage::getKConc() const
{
    return this->kConc;
}

void VdfAnswerMessage::setKConc(int kConc)
{
    this->kConc = kConc;
}

double VdfAnswerMessage::getKappa() const
{
    return this->kappa;
}

void VdfAnswerMessage::setKappa(double kappa)
{
    this->kappa = kappa;
}

double VdfAnswerMessage::getLoadFactorU() const
{
    return this->loadFactorU;
}

void VdfAnswerMessage::setLoadFactorU(double loadFactorU)
{
    this->loadFactorU = loadFactorU;
}

const char * VdfAnswerMessage::getDeviceClass() const
{
    return this->deviceClass.c_str();
}

void VdfAnswerMessage::setDeviceClass(const char * deviceClass)
{
    this->deviceClass = deviceClass;
}

double VdfAnswerMessage::getTrueSpeedFactor() const
{
    return this->trueSpeedFactor;
}

void VdfAnswerMessage::setTrueSpeedFactor(double trueSpeedFactor)
{
    this->trueSpeedFactor = trueSpeedFactor;
}

double VdfAnswerMessage::getClaimedX() const
{
    return this->claimedX;
}

void VdfAnswerMessage::setClaimedX(double claimedX)
{
    this->claimedX = claimedX;
}

double VdfAnswerMessage::getClaimedY() const
{
    return this->claimedY;
}

void VdfAnswerMessage::setClaimedY(double claimedY)
{
    this->claimedY = claimedY;
}

double VdfAnswerMessage::getPosTime() const
{
    return this->posTime;
}

void VdfAnswerMessage::setPosTime(double posTime)
{
    this->posTime = posTime;
}

bool VdfAnswerMessage::isCalibration() const
{
    return this->isCalibration_;
}

void VdfAnswerMessage::setIsCalibration(bool isCalibration)
{
    this->isCalibration_ = isCalibration;
}

int VdfAnswerMessage::getCalibSeq() const
{
    return this->calibSeq;
}

void VdfAnswerMessage::setCalibSeq(int calibSeq)
{
    this->calibSeq = calibSeq;
}

class VdfAnswerMessageDescriptor : public omnetpp::cClassDescriptor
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
        FIELD_isCalibration,
        FIELD_calibSeq,
    };
  public:
    VdfAnswerMessageDescriptor();
    virtual ~VdfAnswerMessageDescriptor();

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

Register_ClassDescriptor(VdfAnswerMessageDescriptor)

VdfAnswerMessageDescriptor::VdfAnswerMessageDescriptor() : omnetpp::cClassDescriptor(omnetpp::opp_typename(typeid(vanet_c1c2::VdfAnswerMessage)), "omnetpp::cPacket")
{
    propertyNames = nullptr;
}

VdfAnswerMessageDescriptor::~VdfAnswerMessageDescriptor()
{
    delete[] propertyNames;
}

bool VdfAnswerMessageDescriptor::doesSupport(omnetpp::cObject *obj) const
{
    return dynamic_cast<VdfAnswerMessage *>(obj)!=nullptr;
}

const char **VdfAnswerMessageDescriptor::getPropertyNames() const
{
    if (!propertyNames) {
        static const char *names[] = {  nullptr };
        omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
        const char **baseNames = base ? base->getPropertyNames() : nullptr;
        propertyNames = mergeLists(baseNames, names);
    }
    return propertyNames;
}

const char *VdfAnswerMessageDescriptor::getProperty(const char *propertyName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? base->getProperty(propertyName) : nullptr;
}

int VdfAnswerMessageDescriptor::getFieldCount() const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? 18+base->getFieldCount() : 18;
}

unsigned int VdfAnswerMessageDescriptor::getFieldTypeFlags(int field) const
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
        FD_ISEDITABLE,    // FIELD_isCalibration
        FD_ISEDITABLE,    // FIELD_calibSeq
    };
    return (field >= 0 && field < 18) ? fieldTypeFlags[field] : 0;
}

const char *VdfAnswerMessageDescriptor::getFieldName(int field) const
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
        "isCalibration",
        "calibSeq",
    };
    return (field >= 0 && field < 18) ? fieldNames[field] : nullptr;
}

int VdfAnswerMessageDescriptor::findField(const char *fieldName) const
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
    if (strcmp(fieldName, "isCalibration") == 0) return baseIndex + 16;
    if (strcmp(fieldName, "calibSeq") == 0) return baseIndex + 17;
    return base ? base->findField(fieldName) : -1;
}

const char *VdfAnswerMessageDescriptor::getFieldTypeString(int field) const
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
        "bool",    // FIELD_isCalibration
        "int",    // FIELD_calibSeq
    };
    return (field >= 0 && field < 18) ? fieldTypeStrings[field] : nullptr;
}

const char **VdfAnswerMessageDescriptor::getFieldPropertyNames(int field) const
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

const char *VdfAnswerMessageDescriptor::getFieldProperty(int field, const char *propertyName) const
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

int VdfAnswerMessageDescriptor::getFieldArraySize(omnetpp::any_ptr object, int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldArraySize(object, field);
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
    switch (field) {
        default: return 0;
    }
}

void VdfAnswerMessageDescriptor::setFieldArraySize(omnetpp::any_ptr object, int field, int size) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldArraySize(object, field, size);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set array size of field %d of class 'VdfAnswerMessage'", field);
    }
}

const char *VdfAnswerMessageDescriptor::getFieldDynamicTypeString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldDynamicTypeString(object,field,i);
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
    switch (field) {
        default: return nullptr;
    }
}

std::string VdfAnswerMessageDescriptor::getFieldValueAsString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValueAsString(object,field,i);
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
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
        case FIELD_isCalibration: return bool2string(pp->isCalibration());
        case FIELD_calibSeq: return long2string(pp->getCalibSeq());
        default: return "";
    }
}

void VdfAnswerMessageDescriptor::setFieldValueAsString(omnetpp::any_ptr object, int field, int i, const char *value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValueAsString(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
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
        case FIELD_isCalibration: pp->setIsCalibration(string2bool(value)); break;
        case FIELD_calibSeq: pp->setCalibSeq(string2long(value)); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfAnswerMessage'", field);
    }
}

omnetpp::cValue VdfAnswerMessageDescriptor::getFieldValue(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValue(object,field,i);
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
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
        case FIELD_isCalibration: return pp->isCalibration();
        case FIELD_calibSeq: return pp->getCalibSeq();
        default: throw omnetpp::cRuntimeError("Cannot return field %d of class 'VdfAnswerMessage' as cValue -- field index out of range?", field);
    }
}

void VdfAnswerMessageDescriptor::setFieldValue(omnetpp::any_ptr object, int field, int i, const omnetpp::cValue& value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValue(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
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
        case FIELD_isCalibration: pp->setIsCalibration(value.boolValue()); break;
        case FIELD_calibSeq: pp->setCalibSeq(omnetpp::checked_int_cast<int>(value.intValue())); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfAnswerMessage'", field);
    }
}

const char *VdfAnswerMessageDescriptor::getFieldStructName(int field) const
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

omnetpp::any_ptr VdfAnswerMessageDescriptor::getFieldStructValuePointer(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldStructValuePointer(object, field, i);
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
    switch (field) {
        default: return omnetpp::any_ptr(nullptr);
    }
}

void VdfAnswerMessageDescriptor::setFieldStructValuePointer(omnetpp::any_ptr object, int field, int i, omnetpp::any_ptr ptr) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldStructValuePointer(object, field, i, ptr);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfAnswerMessage *pp = omnetpp::fromAnyPtr<VdfAnswerMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfAnswerMessage'", field);
    }
}

}  // namespace vanet_c1c2

namespace omnetpp {

}  // namespace omnetpp

